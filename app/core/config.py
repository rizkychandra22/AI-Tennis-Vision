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
    JOB_STORE_PATH: str = "data/jobs.sqlite3"
    JOB_STALE_AFTER_SECONDS: int = 180
    MODELS_DIR: str = "models"

    # Model & Vision
    YOLO_MODEL_NAME: str = "yolov8n.pt"
    BALL_CONF_THRESHOLD: float = 0.35
    TRACKER_BUFFER_SIZE: int = 30

    # Model analysis yang dipakai bersama oleh adapter upload dan live.
    # VIDEO_DETECTOR: "tracknet" | "yolo"   (tracknet otomatis fallback ke yolo kalau bobot nggak ada)
    # VIDEO_BOUNCE:   "catboost" | "repo"   (catboost otomatis fallback ke repo kalau model nggak ada)
    VIDEO_DETECTOR: str = "tracknet"
    VIDEO_BOUNCE: str = "catboost"
    TRACKNET_WEIGHTS: str = "models/tracknet.pt"
    CATBOOST_BOUNCE_MODEL: str = "models/ctb_bounce_split_train.cbm"
    CATBOOST_BOUNCE_THRESHOLD: float = 0.35
    CATBOOST_BOUNCE_FALLBACK_MODEL: str = "models/ctb_regr_bounce.cbm"
    CATBOOST_BOUNCE_FALLBACK_THRESHOLD: float = 0.45
    TORCH_DEVICE: str = "auto"              # "auto" | "cpu" | "cuda"
    # Mesin inference TrackNet: "torch" | "openvino" | "openvino_int8" (ukur dulu pakai tools/bench_tracknet.py)
    TRACKNET_BACKEND: str = "torch"
    TRACKNET_INT8_MODEL: str = "models/tracknet_ov_int8.xml"
    OPENVINO_PRECISION: str = "f32"         # "f32" (aman) | "bf16" (lebih cepat di CPU yang dukung, kurang presisi)
    VIDEO_TRAJECTORY_SAMPLE_MAX: int = 300  # jumlah maksimum titik trajectory_sample (diambil merata)
    VIDEO_SPEED_MIN_KMH: float = 5.0        # di luar rentang ini speed dianggap nggak valid -> null
    VIDEO_SPEED_MAX_KMH: float = 260.0
    # Cara hitung speed upload: "avg_hit_to_bounce" (rata-rata dari pukulan sampai mantul, titik awal = kaki
    # pemain yang mukul) atau "instant_pre_bounce" (cara lama, 1-3 frame sebelum mantul, berisik).
    VIDEO_SPEED_METHOD: str = "avg_hit_to_bounce"
    VIDEO_HIT_MODEL: str = "models/ctb_hit_split_train.cbm"  # dibuat tools/train_bounce_catboost.py --event hit
    VIDEO_HIT_THRESHOLD: float = 0.15       # dipilih di game4 (validation), lihat tasks/report/04
    VIDEO_HIT_MIN_FLIGHT_S: float = 0.25    # waktu terbang pukulan -> mantul yang dianggap masuk akal
    VIDEO_HIT_MAX_FLIGHT_S: float = 2.5
    VIDEO_PERSON_CONF: float = 0.3          # confidence minimum deteksi orang (YOLO COCO kelas 0)
    VIDEO_PERSON_IMGSZ: int = 640           # 1280 = pemain jauh lebih kedeteksi, tapi lebih lambat

    # Kalibrasi lapangan otomatis (mode video). Dipakai kalau calibration_corners nggak dikirim.
    VIDEO_COURT_AUTO: bool = True
    VIDEO_COURT_PORTRAIT_AUTO: bool = False  # model pretrained landscape; aktifkan bila ingin mencoba video portrait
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
