import os
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # App
    APP_NAME: str = "Tennis Vision API"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True
    API_STR: str = "/api/v1"
    HOST: str = "127.0.0.1"
    PORT: int = 8080

    # Directories
    UPLOAD_DIR: str = "data/uploads"
    RESULTS_DIR: str = "data/results"
    MODELS_DIR: str = "models"

    # Model & Vision
    YOLO_MODEL_NAME: str = "yolov8n.pt"
    BALL_CONF_THRESHOLD: float = 0.35
    TRACKER_BUFFER_SIZE: int = 30

    # Pipeline mode VIDEO (upload). Mode live TIDAK memakai setting ini.
    # VIDEO_DETECTOR: "tracknet" | "yolo"   (tracknet otomatis fallback ke yolo kalau bobot nggak ada)
    # VIDEO_BOUNCE:   "catboost" | "repo"   (catboost otomatis fallback ke repo kalau model nggak ada)
    VIDEO_DETECTOR: str = "tracknet"
    VIDEO_BOUNCE: str = "catboost"
    TRACKNET_WEIGHTS: str = "models/tracknet.pt"
    CATBOOST_BOUNCE_MODEL: str = "models/ctb_regr_bounce.cbm"
    TORCH_DEVICE: str = "auto"              # "auto" | "cpu" | "cuda"
    # Mesin inference TrackNet: "torch" | "openvino" | "openvino_int8" (ukur dulu pakai tools/bench_tracknet.py)
    TRACKNET_BACKEND: str = "torch"
    TRACKNET_INT8_MODEL: str = "models/tracknet_ov_int8.xml"
    OPENVINO_PRECISION: str = "f32"         # "f32" (aman) | "bf16" (lebih cepat di CPU yang dukung, kurang presisi)
    VIDEO_TRAJECTORY_SAMPLE_MAX: int = 300  # jumlah maksimum titik trajectory_sample (diambil merata)
    VIDEO_SPEED_MIN_KMH: float = 5.0        # di luar rentang ini speed dianggap nggak valid -> null
    VIDEO_SPEED_MAX_KMH: float = 260.0

    # Kalibrasi lapangan otomatis (mode video). Dipakai kalau calibration_corners nggak dikirim.
    VIDEO_COURT_AUTO: bool = True
    COURT_WEIGHTS: str = "models/court_model.pt"
    VIDEO_COURT_SAMPLES: int = 5             # jumlah frame (tersebar sepanjang video) yang dideteksi
    VIDEO_COURT_MAX_JITTER_PX: float = 15.0  # pojok geser lebih dari ini antar frame -> dianggap gagal (kamera gerak?)
    VIDEO_COURT_REFINE: bool = True
    # Garis samping IN/OUT jalur upload: singles (8,23 m) atau doubles (10,97 m). Bisa diganti per upload
    # lewat field form `game_mode`. Servis (harus masuk kotak servis) belum dibedakan di kedua mode.
    VIDEO_GAME_MODE: str = "singles"

    # Upload & job background (mode video)
    MAX_UPLOAD_MB: int = 500                # upload lebih besar ditolak (413)
    KEEP_UPLOADS: bool = False              # False = file video dihapus setelah diproses
    VIDEO_JOB_WORKERS: int = 1              # jumlah video yang diproses bareng (CPU-bound, 1 paling aman)

    # ITF Standard Court Dimensions (in meters)
    # Origin (0,0) is at the center of the court (at the net)
    COURT_LENGTH: float = 23.77       # Total length: 78 feet
    COURT_SINGLES_WIDTH: float = 8.23  # Singles width: 27 feet
    COURT_DOUBLES_WIDTH: float = 10.97 # Doubles width: 36 feet
    SERVICE_LINE_DIST: float = 6.40    # Distance from net to service line: 21 feet
    NET_HEIGHT_CENTER: float = 0.914   # 3 feet
    BALL_RADIUS_METERS: float = 0.033  # ~3.3 cm (ITF standard diameter ~6.54-6.86 cm)

    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
        "https://*.vercel.app",
        "*"
    ]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
