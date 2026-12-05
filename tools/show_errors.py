# -*- coding: utf-8 -*-
"""In đáp án và kết quả của hệ thống cạnh nhau cho vài ảnh, để thấy lỗi nằm ở đâu.

Chạy trong D:\\hoadon-ocr (đã bật venv):
    python tools\\show_errors.py --images real_batch2 --truth evaluation\\ground_truth_batch2.json hd13.jpg hd15.jpg

Mỗi ảnh mất khoảng 1 phút (chạy OCR lại). Ngoài in ra màn hình, kết quả OCR thô của từng ảnh
được lưu vào evaluation\\ocr_raw_<tên ảnh>.txt để xem hệ thống đã đọc ra những dòng chữ nào.
"""
import argparse
import json
import pprint
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import extractor  # noqa: E402
import ocr_engine  # noqa: E402


def fmt_item(i):
    return f"{i.get('name')} | {i.get('quantity')} x {i.get('unit_price')} = {i.get('amount')}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+", help="tên các ảnh cần xem, ví dụ hd13.jpg hd15.jpg")
    ap.add_argument("--images", default=str(ROOT / "real_batch2"))
    ap.add_argument("--truth", default=str(ROOT / "evaluation" / "ground_truth_batch2.json"))
    args = ap.parse_args()

    truth = json.loads(Path(args.truth).read_text(encoding="utf-8"))
    for name in args.files:
        gt = truth.get(name)
        if gt is None:
            print(f"[bỏ qua] {name} không có trong file đáp án")
            continue
        path = Path(args.images) / name
        if not path.exists():
            print(f"[bỏ qua] không thấy ảnh {path}")
            continue

        ocr = ocr_engine.run_ocr(path)
        res = extractor.extract_invoice(ocr)

        raw_path = ROOT / "evaluation" / f"ocr_raw_{Path(name).stem}.txt"
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_text(pprint.pformat(ocr, width=200), encoding="utf-8")

        print("\n" + "=" * 70)
        print(name)
        print("=" * 70)
        print(f"Cửa hàng : đáp án = {gt.get('store_name')!r:<35} hệ thống = {res.get('store_name')!r}")
        print(f"Ngày     : đáp án = {gt.get('invoice_date')!r:<35} hệ thống = {res.get('invoice_date')!r}")
        print(f"Tổng tiền: đáp án = {gt.get('total')!r:<35} hệ thống = {res.get('total')!r}")
        print("Sản phẩm trong đáp án:")
        for i in gt["items"]:
            print("   -", fmt_item(i))
        print("Sản phẩm hệ thống nhận được:")
        if not res["items"]:
            print("   (không có)")
        for i in res["items"]:
            print("   -", fmt_item(i))
        print(f"OCR thô đã lưu: {raw_path}")


if __name__ == "__main__":
    main()
