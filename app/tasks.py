from .celery_app import celery_app
from ultralytics import YOLO
import cv2
import json
import os
from datetime import datetime
from .models import SessionLocal, VideoProcessingResult
from .utils.video_utils import VideoProcessor

model = None
def load_model():
    """Ленивая загрузка модели YOLO"""
    global model
    if model is None:
        print("Загружаю YOLOv8...")
        model = YOLO('yolov8n.pt')
        print("Модель загружена")
    return model


@celery_app.task(bind=True, name="process_video")
def process_video_task(self, video_path: str, original_filename: str, fps_to_process: int = 1):
    """
    Обработка видео: извлекает кадры и детектит жирафов
    """
    print(f"Начата обработка видео: {original_filename}")

    try:
        # 1. Инициализация
        self.update_state(
            state='PROGRESS',
            meta={
                "status": "Начинаю обработку видео...",
                "progress": 5,
                "current_stage": "initialization",
                "total_stages": 5
            }
        )

        # Создаем директории
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base_dir = os.path.dirname(video_path)
        frames_dir = os.path.join(base_dir, "frames", timestamp)
        results_dir = os.path.join(base_dir, "results", timestamp)
        os.makedirs(frames_dir, exist_ok=True)
        os.makedirs(results_dir, exist_ok=True)

        # Извлечение кадров
        self.update_state(
            state='PROGRESS',
            meta={
                "status": "Извлекаю кадры из видео...",
                "progress": 15,
                "current_stage": "extracting_frames",
                "total_stages": 5
            }
        )

        frame_paths, video_metadata = VideoProcessor.extract_frames(
            video_path, frames_dir, fps=fps_to_process
        )

        total_frames = len(frame_paths)
        print(f"Извлечено кадров: {total_frames}")

        # ДЕТЕКЦИЯ
        yolo_model = load_model()
        GIRAFFE_CLASS_ID = 23

        giraffes_by_second = {}
        max_giraffes = 0
        total_giraffes_all_frames = 0
        frame_results = []

        for i, frame_path in enumerate(frame_paths):
            # Обновляем прогресс каждые 10 кадров
            if i % 10 == 0 or i == total_frames - 1:
                progress = 15 + int((i + 1) / total_frames * 60)
                self.update_state(
                    state='PROGRESS',
                    meta={
                        "status": f"Обработка кадра {i + 1}/{total_frames}",
                        "progress": progress,
                        "current_frame": i + 1,
                        "total_frames": total_frames,
                        "current_stage": "detection",
                        "total_stages": 5
                    }
                )

            # Обработка кадра
            frame = cv2.imread(frame_path)
            results = yolo_model(frame, conf=0.25, iou=0.5, verbose=False)

            giraffe_count = 0
            frame_detections = []

            for result in results:
                if result.boxes is not None:
                    for box in result.boxes:
                        class_id = int(box.cls[0])
                        if class_id == GIRAFFE_CLASS_ID:
                            giraffe_count += 1
                            confidence = float(box.conf[0])
                            x1, y1, x2, y2 = map(int, box.xyxy[0])

                            detection = {
                                "frame": i,
                                "second": i // fps_to_process,
                                "bbox": [x1, y1, x2, y2],
                                "confidence": confidence
                            }
                            frame_detections.append(detection)
            result_frame_path = os.path.join(results_dir, f"frame_{i:06d}.jpg")
            cv2.imwrite(result_frame_path, frame)
            total_giraffes_all_frames += giraffe_count
            max_giraffes = max(max_giraffes, giraffe_count)

            second = i // fps_to_process
            if str(second) not in giraffes_by_second:
                giraffes_by_second[str(second)] = 0
            giraffes_by_second[str(second)] += giraffe_count

            frame_results.append({
                "f": i,
                "s": second,
                "c": giraffe_count,
                "d": len(frame_detections)
            })

        print(f"Обнаружено жирафов: {total_giraffes_all_frames}")

        processed_video_path = os.path.join(results_dir, "result_video.mp4")
        result_frame_paths = [os.path.join(results_dir, f"frame_{i:06d}.jpg")
                              for i in range(total_frames)]
        VideoProcessor.create_video_from_frames(result_frame_paths, processed_video_path, fps=fps_to_process)


        # 5. Сохранение в БД
        self.update_state(
            state='PROGRESS',
            meta={
                "status": "Сохраняю результаты в базу данных...",
                "progress": 90,
                "current_stage": "saving_database",
                "total_stages": 5
            }
        )

        db = SessionLocal()
        try:
            video_result = db.query(VideoProcessingResult).filter(
                VideoProcessingResult.original_filename == original_filename
            ).first()

            if video_result:
                video_result.processed_video_path = processed_video_path
                video_result.duration = video_metadata['duration']
                video_result.fps = video_metadata['fps']
                video_result.total_frames = video_metadata['total_frames']
                video_result.processed_frames = total_frames
                video_result.total_giraffes = total_giraffes_all_frames
                video_result.max_giraffes_per_frame = max_giraffes
                video_result.avg_giraffes_per_frame = total_giraffes_all_frames / total_frames if total_frames > 0 else 0
                video_result.giraffes_by_second = json.dumps(giraffes_by_second)
                video_result.frame_results_json = json.dumps(frame_results)
                video_result.status = "completed"
                video_result.completed_at = datetime.utcnow()

                result_id = video_result.id
                print(f"Обновлена запись в БД: ID={result_id}")
            else:
                video_result = VideoProcessingResult(
                    original_filename=original_filename,
                    processed_video_path=processed_video_path,
                    duration=video_metadata['duration'],
                    fps=video_metadata['fps'],
                    total_frames=video_metadata['total_frames'],
                    processed_frames=total_frames,
                    total_giraffes=total_giraffes_all_frames,
                    max_giraffes_per_frame=max_giraffes,
                    avg_giraffes_per_frame=total_giraffes_all_frames / total_frames if total_frames > 0 else 0,
                    giraffes_by_second=json.dumps(giraffes_by_second),
                    frame_results_json=json.dumps(frame_results),
                    status="completed",
                    created_at=datetime.utcnow(),
                    completed_at=datetime.utcnow()
                )
                db.add(video_result)
                result_id = video_result.id
                print(f"Новая запись в БД: ID={result_id}")

            db.commit()
            print(f"БД обновлена успешно!")

        except Exception as e:
            db.rollback()
            print(f"Ошибка сохранения в БД: {e}")
            import traceback
            traceback.print_exc()
            result_id = None
        finally:
            db.close()

        final_result = {
            "success": True,
            "result_id": result_id,
            "total_frames": total_frames,
            "total_giraffes": total_giraffes_all_frames,
            "max_giraffes_per_frame": max_giraffes,
            "avg_giraffes_per_frame": total_giraffes_all_frames / total_frames if total_frames > 0 else 0,
            "duration": video_metadata['duration'],
            "processed_video_path": processed_video_path,
            "giraffes_by_second": giraffes_by_second,
            "message": f"Обработано {total_frames} кадров. Всего жирафов: {total_giraffes_all_frames}",
            "progress": 100,
            "status": "Завершено!",
            "current_stage": "completed",
            "total_stages": 5
        }

        self.update_state(
            state='PROGRESS',
            meta={
                "status": "✅ Обработка завершена!",
                "progress": 100,
                "current_stage": "completed",
                "total_stages": 5
            }
        )

        print(f"Задача завершена успешно!")

        return final_result

    except Exception as e:
        print(f"ОШИБКА В ЗАДАЧЕ: {e}")
        import traceback
        traceback.print_exc()
        self.update_state(
            state='PROGRESS',
            meta={
                "status": f"Ошибка: {str(e)}",
                "progress": 0,
                "current_stage": "error",
                "total_stages": 5
            }
        )
        return {
            "error": str(e),
            "success": False,
            "message": f"Ошибка обработки: {str(e)}",
            "progress": 0,
            "status": "Ошибка"
        }