# -*- coding: utf-8 -*-
"""Đánh giá độ chính xác của hệ thống trên tập hóa đơn thử nghiệm.

Cách dùng:
    python tools/evaluate.py                                  # dùng sample_invoices + evaluation/ground_truth.json
    python tools/evaluate.py --images ảnh_của_tôi --truth evaluation/ground_truth.json

File ground_truth.json: với mỗi ảnh, bạn tự gõ đáp án đúng (tên cửa hàng, ngày, tổng tiền, các sản phẩm).
Kết quả in ra màn hình và lưu vào evaluation/report.csv -> đưa vào chương "Kiểm thử và đánh giá" của báo cáo.
"""
import argparse
import csv
import difflib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import extractor  # noqa: E402
import ocr_engine  # noqa: E402


def sim(a, b):
    return difflib.SequenceMatcher(None, extractor.fold(a or ""), extractor.fold(b or "")).ratio()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", default=str(ROOT / "sample_invoices"))
    ap.add_argument("--truth", default=str(ROOT / "evaluation" / "ground_truth.json"))
    ap.add_argument("--out", default=str(ROOT / "evaluation" / "report.csv"))
    args = ap.parse_args()

    truth = json.loads(Path(args.truth).read_text(encoding="utf-8"))
    rows = []
    for name, gt in truth.items():
        path = Path(args.images) / name
        if not path.exists():
            print(f"[bỏ qua] không thấy ảnh {path}")
            continue
        t0 = time.time()
        res = extractor.extract_invoice(ocr_engine.run_ocr(path))
        elapsed = time.time() - t0

        pred_items, gt_items = res["items"], gt["items"]
        matched = sum(
            any(sim(g["name"], p["name"]) >= 0.7 and g["amount"] == p["amount"] for p in pred_items)
            for g in gt_items)
        rows.append({
            "ảnh": name,
            # đáp án không có tên cửa hàng (null/trống) -> "" = không chấm tiêu chí này
            "tên cửa hàng đúng": (int(sim(gt["store_name"], res["store_name"]) >= 0.8) if gt.get("store_name") else ""),
            "ngày đúng": int(gt["invoice_date"] == res["invoice_date"]),
            "tổng tiền đúng": int(gt["total"] == res["total"]),
            "sản phẩm đúng": matched,
            "sản phẩm thực tế": len(gt_items),
            "sản phẩm nhận được": len(pred_items),
            "độ tin cậy OCR": round(res["confidence"] or 0, 3),
            "thời gian (s)": round(elapsed, 2),
        })

    if not rows:
        sys.exit("Không có ảnh nào để đánh giá.")
    n = len(rows)
    tot_gt = sum(r["sản phẩm thực tế"] for r in rows)
    tot_pred = sum(r["sản phẩm nhận được"] for r in rows)
    tot_ok = sum(r["sản phẩm đúng"] for r in rows)
    store_rows = [r for r in rows if r["tên cửa hàng đúng"] != ""]   # chỉ các ảnh có tên cửa hàng trong đáp án

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8-sig") as f:  # utf-8-sig để Excel mở không lỗi font
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    print(f"\nĐánh giá trên {n} hóa đơn")
    print("-" * 52)
    for r in rows:
        st = r["tên cửa hàng đúng"] if r["tên cửa hàng đúng"] != "" else "-"
        print(f"{r['ảnh']:<24} cửa hàng:{st} ngày:{r['ngày đúng']} tổng:{r['tổng tiền đúng']} "
              f"sp:{r['sản phẩm đúng']}/{r['sản phẩm thực tế']}  {r['thời gian (s)']}s")
    print("-" * 52)
    if store_rows:
        print(f"Tên cửa hàng đúng : {sum(r['tên cửa hàng đúng'] for r in store_rows) / len(store_rows):.1%}"
              f"   (tính trên {len(store_rows)}/{n} ảnh có tên cửa hàng)")
    else:
        print("Tên cửa hàng đúng : không có ảnh nào có tên cửa hàng trong đáp án")
    print(f"Ngày lập đúng     : {sum(r['ngày đúng'] for r in rows) / n:.1%}")
    print(f"Tổng tiền đúng    : {sum(r['tổng tiền đúng'] for r in rows) / n:.1%}")
    print(f"Sản phẩm - recall : {tot_ok / tot_gt:.1%}   precision: {tot_ok / max(tot_pred, 1):.1%}")
    print(f"Thời gian TB      : {sum(r['thời gian (s)'] for r in rows) / n:.2f} s/ảnh")
    print(f"\nĐã lưu báo cáo chi tiết: {args.out}")


if __name__ == "__main__":
    main()
