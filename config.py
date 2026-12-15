
"""Cấu hình chung của hệ thống."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
DB_PATH = BASE_DIR / "data" / "invoices.db"


OCR_ENGINE = os.getenv("OCR_ENGINE", "paddle").lower()

OCR_LANG = os.getenv("OCR_LANG", "vi")

ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
MAX_UPLOAD_MB = 10

MAX_IMAGE_SIDE = 2000

MIN_IMAGE_SIDE = 800

HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "5000"))
