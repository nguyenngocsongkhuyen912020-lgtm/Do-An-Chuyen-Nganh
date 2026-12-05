# -*- coding: utf-8 -*-
"""Chạy OCR một lần cho cả thư mục ảnh và lưu kết quả OCR thô của từng ảnh.

Chạy trong D:\\hoadon-ocr (đã bật venv):
    python tools\\dump_ocr_raw.py --images real_batch2

Mỗi ảnh tạo một file evaluation\\ocr_raw_<tên ảnh>.txt (cùng định dạng với show_errors.py).
Mục đích: gửi các file này để phân tích và thử sửa extractor.py mà không phải chờ OCR chạy lại
(OCR mất khoảng 40 giây mỗi ảnh, còn chạy extractor trên file đã lưu thì gần như tức thì).
"""
import argparse
import pprint
import sys
import time
from pathlib import Path

# Khi chuyển hướng đầu ra vào file (*> log.txt), Windows dùng bảng mã cp1252 và sẽ báo lỗi khi in chữ tiếng Việt.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import ocr_engine  # noqa: E402

EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("only", nargs="*", help="(tuỳ chọn) chỉ chạy các ảnh này, ví dụ hd8.jpg hd12.jpg")
    ap.add_argument("--images", default=str(ROOT / "real_batch2"))
    ap.add_argument("--out", default=str(ROOT / "evaluation"))
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in Path(args.images).iterdir() if p.suffix.lower() in EXTS)
    if args.only:
        files = [p for p in files if p.name in set(args.only)]
    if not files:
        sys.exit(f"Không thấy ảnh nào trong {args.images}")

    for k, path in enumerate(files, 1):
        print(f"=== [{k}/{len(files)}] {path.name}", flush=True)   # dòng này giúp đọc log biết thông báo [OCR] thuộc ảnh nào
        t0 = time.time()
        items = ocr_engine.run_ocr(path)
        target = out_dir / f"ocr_raw_{path.stem}.txt"
        target.write_text(pprint.pformat(items, width=200), encoding="utf-8")
        print(f"    đã lưu {target.name} ({len(items)} ô chữ, {time.time() - t0:.1f}s)", flush=True)

    print(f"\nXong {len(files)} ảnh. Các file nằm trong {out_dir}")


if __name__ == "__main__":
    main()
