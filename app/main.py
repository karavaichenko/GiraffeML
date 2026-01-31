from fastapi import FastAPI, Request, File, UploadFile, HTTPException, BackgroundTasks, Form
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse, StreamingResponse
from celery.result import AsyncResult
import os
from datetime import datetime
import json
from app.tasks import process_video_task
from app.models import get_db, SessionLocal, VideoProcessingResult
from sqlalchemy.orm import Session
from fastapi import Depends
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, Date, cast, desc
import uvicorn
import shutil
import pandas as pd
from io import BytesIO
from fastapi.responses import StreamingResponse

app = FastAPI(title="Giraffe Detector API")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
VIDEO_DIR = os.path.join(UPLOAD_DIR, "videos")
os.makedirs(VIDEO_DIR, exist_ok=True)

app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "app", "templates"))


@app.get("/")
async def video_page(request: Request, db: Session = Depends(get_db)):
    """Основная страница"""
    video_history = db.query(VideoProcessingResult).order_by(
        VideoProcessingResult.created_at.desc()
    ).limit(20).all()

    return templates.TemplateResponse("video.html", {
        "request": request,
        "video_history": video_history
    })


@app.post("/upload_video/")
async def upload_video(
        file: UploadFile = File(...),
        fps: int = Form(1),
        background_tasks: BackgroundTasks = None
):
    """Загрузка видео и запуск обработки"""
    allowed_types = ['video/mp4', 'video/avi', 'video/mov', 'video/mkv', 'video/webm']
    if file.content_type not in allowed_types:
        ext = os.path.splitext(file.filename)[1].lower()
        if ext not in ['.mp4', '.avi', '.mov', '.mkv', '.webm']:
            raise HTTPException(status_code=400, detail="Неподдерживаемый формат видео")

    # Сохраняем видео
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{timestamp}_{file.filename}"
    video_path = os.path.join(VIDEO_DIR, filename)

    with open(video_path, "wb") as buffer:
        content = await file.read()
        buffer.write(content)

    # Запускаем задачу обработки видео
    task = process_video_task.delay(video_path, filename, fps)

    db = SessionLocal()
    try:
        video_result = VideoProcessingResult(
            original_filename=filename,
            celery_task_id=task.id,
            status="processing",
            created_at=datetime.utcnow()
        )
        db.add(video_result)
        db.commit()
        video_id = video_result.id
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Ошибка БД: {str(e)}")
    finally:
        db.close()

    return JSONResponse({
        "message": "Видео загружено, начата обработка",
        "task_id": task.id,
        "video_id": video_id,
        "filename": filename,
        "fps": fps
    })


@app.get("/video_task/{task_id}")
async def get_video_task_status(task_id: str):
    """Статус обработки видео"""
    task_result = AsyncResult(task_id)

    if task_result.state == 'PROGRESS' or task_result.state == 'PROCESSING':
        result_info = task_result.info
        if isinstance(result_info, dict):
            return {
                "task_id": task_id,
                "status": task_result.state,
                "result": result_info  # Теперь здесь будут метаданные!
            }

    return {
        "task_id": task_id,
        "status": task_result.state,
        "result": task_result.result if task_result.ready() else None
    }


@app.get("/video_result/{video_id}")
async def get_video_result(video_id: int, db: Session = Depends(get_db)):
    """Получение результатов обработки видео"""
    result = db.query(VideoProcessingResult).filter(VideoProcessingResult.id == video_id).first()

    if not result:
        raise HTTPException(status_code=404, detail="Результат не найден")

    giraffes_by_second = json.loads(result.giraffes_by_second) if result.giraffes_by_second else {}
    frame_results = json.loads(result.frame_results_json) if result.frame_results_json else []

    return {
        "id": result.id,
        "original_filename": result.original_filename,
        "status": result.status,
        "duration": result.duration,
        "fps": result.fps,
        "total_frames": result.total_frames,
        "processed_frames": result.processed_frames,
        "total_giraffes": result.total_giraffes,
        "max_giraffes_per_frame": result.max_giraffes_per_frame,
        "avg_giraffes_per_frame": result.avg_giraffes_per_frame,
        "giraffes_by_second": giraffes_by_second,
        "frame_results": frame_results[:10],  # Первые 10 кадров
        "created_at": result.created_at,
        "completed_at": result.completed_at,
        "video_url": f"/video_results/{video_id}/video" if result.processed_video_path else None,
    }


@app.get("/video_results/{video_id}/video")
async def get_processed_video(video_id: int, db: Session = Depends(get_db)):
    """Получение обработанного видео"""
    result = db.query(VideoProcessingResult).filter(VideoProcessingResult.id == video_id).first()

    video_path = result.processed_video_path


    mime_type = "video/mp4"
    if video_path.endswith('.avi'):
        mime_type = "video/x-msvideo"
    elif video_path.endswith('.mov'):
        mime_type = "video/quicktime"
    elif video_path.endswith('.webm'):
        mime_type = "video/webm"

    file_size = os.path.getsize(video_path)
    return FileResponse(
        video_path,
        media_type=mime_type,
        filename=os.path.basename(video_path),
        headers={
            "Content-Disposition": f"inline; filename=\"{os.path.basename(video_path)}\"",
            "Accept-Ranges": "bytes",
            "Content-Length": str(file_size)
        }
    )


@app.get("/api/video_history")
async def get_video_history(db: Session = Depends(get_db)):
    """История обработки видео"""
    videos = db.query(VideoProcessingResult).order_by(
        VideoProcessingResult.created_at.desc()
    ).limit(50).all()

    return [
        {
            "id": video.id,
            "filename": video.original_filename,
            "duration": video.duration,
            "total_giraffes": video.total_giraffes,
            "status": video.status,
            "created_at": video.created_at.isoformat(),
            "completed_at": video.completed_at.isoformat() if video.completed_at else None,
            "has_video": bool(video.processed_video_path),
            "thumbnail_url": f"/video_results/{video.id}/thumbnail" if video.thumbnail_path else None
        }
        for video in videos
    ]


@app.get("/video_results/{video_id}/download_report")
async def download_video_report(video_id: int, db: Session = Depends(get_db)):
    """Скачивание отчета в Excel"""
    result = db.query(VideoProcessingResult).filter(VideoProcessingResult.id == video_id).first()

    if not result:
        raise HTTPException(status_code=404, detail="Видео не найдено")

    giraffes_by_second = json.loads(result.giraffes_by_second) if result.giraffes_by_second else {}

    seconds_data = []
    for second_str, count in giraffes_by_second.items():
        try:
            second = int(second_str)
            seconds_data.append({
                "Секунда": second,
                "Количество жирафов": count,
                "Время (мм:сс)": f"{second // 60:02d}:{second % 60:02d}"
            })
        except:
            continue

    df_detailed = pd.DataFrame(seconds_data)

    if seconds_data:
        max_count = max(giraffes_by_second.values())
        max_second = max(giraffes_by_second.items(), key=lambda x: x[1])[0]
        total_seconds = len(seconds_data)
        seconds_with_giraffes = sum(1 for count in giraffes_by_second.values() if count > 0)
        avg_per_second = result.total_giraffes / total_seconds if total_seconds > 0 else 0

        summary_data = [{
            "Метрика": "Общее количество жирафов",
            "Значение": result.total_giraffes
        }, {
            "Метрика": "Максимум в секунду",
            "Значение": max_count
        }, {
            "Метрика": "Секунда с максимумом",
            "Значение": f"{int(max_second) // 60:02d}:{int(max_second) % 60:02d}"
        }, {
            "Метрика": "Среднее в секунду",
            "Значение": f"{avg_per_second:.2f}"
        }, {
            "Метрика": "Секунд с жирафами",
            "Значение": f"{seconds_with_giraffes} из {total_seconds}"
        }, {
            "Метрика": "Процент времени с жирафами",
            "Значение": f"{(seconds_with_giraffes / total_seconds * 100):.1f}%"
        }, {
            "Метрика": "Длительность видео",
            "Значение": f"{int(result.duration)} сек ({result.duration // 60:.0f} мин {result.duration % 60:.0f} сек)"
        }, {
            "Метрика": "Обработано кадров",
            "Значение": result.processed_frames
        }]
    else:
        summary_data = [{"Метрика": "Нет данных", "Значение": "0"}]

    df_summary = pd.DataFrame(summary_data)

    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df_summary.to_excel(writer, sheet_name='Сводка', index=False)
        df_detailed.to_excel(writer, sheet_name='Детали по секундам', index=False)

        if len(seconds_data) > 0:
            chart_df = pd.DataFrame({
                'Секунда': list(range(int(result.duration))),
                'Жирафы': [giraffes_by_second.get(str(i), 0) for i in range(int(result.duration))]
            })
            chart_df.to_excel(writer, sheet_name='Полные данные', index=False)

    output.seek(0)

    filename = f"giraffe_report_video_{video_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@app.get("/video_result/{video_id}")
async def get_video_result(video_id: int, db: Session = Depends(get_db)):
    """Получение результатов обработки видео"""
    result = db.query(VideoProcessingResult).filter(VideoProcessingResult.id == video_id).first()

    if not result:
        raise HTTPException(status_code=404, detail="Результат не найдено")

    giraffes_by_second = json.loads(result.giraffes_by_second) if result.giraffes_by_second else {}
    frame_results = json.loads(result.frame_results_json) if result.frame_results_json else []

    total_frames_display = int(result.total_frames) if result.total_frames else 0

    duration_min = int(result.duration // 60) if result.duration else 0
    duration_sec = int(result.duration % 60) if result.duration else 0

    return {
        "id": result.id,
        "original_filename": result.original_filename,
        "status": result.status,
        "duration": result.duration,
        "duration_formatted": f"{duration_min} мин {duration_sec} сек",
        "fps": result.fps,
        "total_frames": total_frames_display,  # Целое число!
        "processed_frames": result.processed_frames,
        "total_giraffes": result.total_giraffes,
        "max_giraffes_per_frame": result.max_giraffes_per_frame,
        "avg_giraffes_per_frame": result.avg_giraffes_per_frame,
        "giraffes_by_second": giraffes_by_second,
        "frame_results": frame_results[:10],
        "created_at": result.created_at,
        "completed_at": result.completed_at,
        "video_url": f"/video_results/{video_id}/video" if result.processed_video_path else None,
        "thumbnail_url": f"/video_results/{video_id}/thumbnail" if result.thumbnail_path else None,
        "report_url": f"/video_results/{video_id}/download_report"  # Ссылка на скачивание отчета
    }

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)