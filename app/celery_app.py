from celery import Celery
import os

redis_url = os.getenv("REDIS_URL", "redis://localhost:6380/0")

celery_app = Celery(
    "giraffe_detector",
    broker=redis_url,
    backend=redis_url,
    include=["app.tasks"]
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Europe/Moscow",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=30 * 60,
)

celery_app.autodiscover_tasks()