import cv2
import os
from typing import List, Tuple, Dict


class VideoProcessor:
    @staticmethod
    def extract_frames(video_path: str, output_dir: str, fps: int = 1) -> Tuple[List[str], Dict]:
        """
        Извлекает кадры из видео
        """
        os.makedirs(output_dir, exist_ok=True)

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise ValueError(f"Не удалось открыть видео: {video_path}")

        # Метаданные видео
        video_fps = int(cap.get(cv2.CAP_PROP_FPS))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        duration = total_frames / video_fps
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        metadata = {
            'fps': video_fps,
            'total_frames': total_frames,
            'duration': duration,
            'width': width,
            'height': height,
            'extract_fps': fps
        }

        # Извлекаем кадры
        frame_paths = []
        frame_interval = max(1, video_fps // fps)

        for frame_num in range(0, total_frames, frame_interval):
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
            ret, frame = cap.read()

            if not ret:
                break
            frame_filename = f"frame_{frame_num:06d}.jpg"
            frame_path = os.path.join(output_dir, frame_filename)
            cv2.imwrite(frame_path, frame)
            frame_paths.append(frame_path)

        cap.release()

        return frame_paths, metadata

    @staticmethod
    def create_video_from_frames(frame_paths: List[str], output_path: str, fps: int = 10):
        """
        Создает видео из кадров с bounding boxes
        """
        if not frame_paths:
            raise ValueError("Нет кадров для создания видео")

        # Читаем первый кадр для определения размера
        sample_frame = cv2.imread(frame_paths[0])
        height, width = sample_frame.shape[:2]

        # Создаем VideoWriter
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))

        # Записываем кадры
        for frame_path in sorted(frame_paths):
            frame = cv2.imread(frame_path)
            out.write(frame)

        out.release()

    @staticmethod
    def create_thumbnail(video_path: str, output_path: str, time_sec: int = 5):
        """Создает превью из видео"""
        cap = cv2.VideoCapture(video_path)
        fps = int(cap.get(cv2.CAP_PROP_FPS))
        frame_num = time_sec * fps

        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
        ret, frame = cap.read()

        if ret:
            cv2.imwrite(output_path, frame)

        cap.release()
        return ret

    @staticmethod
    def get_video_info(video_path: str) -> Dict:
        """Получает информацию о видео"""
        cap = cv2.VideoCapture(video_path)

        info = {
            'fps': int(cap.get(cv2.CAP_PROP_FPS)),
            'total_frames': int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
            'width': int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
            'height': int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
            'duration': int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) / int(cap.get(cv2.CAP_PROP_FPS))
        }

        cap.release()
        return info