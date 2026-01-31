from sqlalchemy import create_engine, Column, Integer, String, DateTime, Text, Float, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime
from dotenv import load_dotenv
import os

load_dotenv()
URL = os.getenv('DB_URL')
DATABASE_URL = URL

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class VideoProcessingResult(Base):
    __tablename__ = "video_processing_results"

    id = Column(Integer, primary_key=True, index=True)
    original_filename = Column(String)
    processed_video_path = Column(String)
    thumbnail_path = Column(String)
    duration = Column(Float)
    fps = Column(Float)
    total_frames = Column(Integer)
    processed_frames = Column(Integer)
    total_giraffes = Column(Integer)
    max_giraffes_per_frame = Column(Integer)
    avg_giraffes_per_frame = Column(Float)
    giraffes_by_second = Column(JSON)
    frame_results_json = Column(Text)
    full_stats_path = Column(String)
    celery_task_id = Column(String, nullable=True)
    status = Column(String, default="processing")
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)

Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()