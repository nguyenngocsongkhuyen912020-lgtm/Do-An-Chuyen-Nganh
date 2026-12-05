# -*- coding: utf-8 -*-
"""Cấu hình chung của hệ thống."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
DB_PATH = BASE_DIR / "data" / "invoices.db"

# Engine OCR: "paddle" (mặc định, đúng theo đề cương) hoặc "tesseract" (dự phòng)
OCR_ENGINE = os.getenv("OCR_ENGINE", "paddle").lower()
# Ngôn ngữ nhận dạng của PaddleOCR (vi = tiếng Việt). Nếu lỗi sẽ tự thử "latin" rồi "en".
OCR_LANG = os.getenv("OCR_LANG", "vi")

ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
MAX_UPLOAD_MB = 10
# Ảnh có cạnh dài hơn giá trị này sẽ được thu nhỏ để OCR nhanh hơn
MAX_IMAGE_SIDE = 2000
# Ảnh có cạnh ngắn hơn giá trị này sẽ được phóng to để dễ nhận dạng
MIN_IMAGE_SIDE = 800

HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "5000"))
