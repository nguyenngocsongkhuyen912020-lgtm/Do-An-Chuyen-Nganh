# -*- coding: utf-8 -*-
"""Chuyển file Excel đáp án (ground_truth_template.xlsx) thành file ground_truth JSON đúng định dạng của tools/evaluate.py,
đồng thời kiểm tra lỗi gõ.

Chạy trong thư mục dự án (D:\\hoadon-ocr, đã bật venv):
    python make_ground_truth.py ground_truth_template.xlsx --images real_invoices --out evaluation/ground_truth_real.json
Thêm --merge evaluation/ground_truth.json nếu muốn gộp cả 4 mẫu cũ (mau1..mau4) vào cùng một file.

Định dạng đầu ra (khớp với evaluate.py): khóa là tên ảnh, giá trị gồm
    store_name, invoice_date, total, items[{name, quantity, unit_price, amount}]
Hóa đơn không in tên cửa hàng: để trống ô store trong Excel -> store_name = null, evaluate.py sẽ không chấm tiêu chí này.
"""
import argparse
import json
import os
import sys
from datetime import date, datetime

from openpyxl import load_workbook


def to_int(v):
    if v is None or str(v).strip() == "":
        return None
    try:
        f = float(str(v).replace(",", "").strip())
    except ValueError:
        return None
    return int(f) if f.is_integer() else f


def norm_store(v):
    """Tên cửa hàng đã chuẩn hóa. Hóa đơn không in tên cửa hàng thì để trống ô store -> None (bỏ qua khi chấm)."""
    s = str(v or "").strip()
    return s if s else None


def to_date(v):
    if isinstance(v, (datetime, date)):
        return v.strftime("%Y-%m-%d")
    s = str(v or "").strip()
    try:
        return datetime.strptime(s, "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        return None


def build_record(store, dt, total, items):
    """Chỗ duy nhất quy định định dạng một hóa đơn (khớp evaluate.py)."""
    return {
        "store_name": store,
        "invoice_date": dt,
        "total": total,
        "items": [{"name": i["name"], "quantity": i["qty"], "unit_price": i["price"], "amount": i["amount"]} for i in items],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx")
    ap.add_argument("--out", default="ground_truth_real.json")
    ap.add_argument("--merge", help="gộp thêm một file ground_truth.json có sẵn (ảnh trùng tên thì lấy bản mới)")
    ap.add_argument("--images", help="thư mục chứa ảnh để kiểm tra tên file")
    args = ap.parse_args()

    ws = load_workbook(args.xlsx, data_only=True)["GroundTruth"]
    errors, warnings = [], []
    invoices = {}   # file -> dict

    header = [str(c.value or "").strip() for c in ws[1]]
    idx = {h: i for i, h in enumerate(header) if h}
    has_check_col = "da_kiem_tra" in idx          # file do prefill_ground_truth.py tạo ra thì có cột này

    for r, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        cell = lambda h: row[idx[h]] if h in idx and idx[h] < len(row) else None
        file, store, dt, total, name, qty, price, amount = (cell(h) for h in
            ("file", "store", "date", "total", "name", "qty", "price", "amount"))
        if not any([file, store, dt, total, name, qty, price, amount]):
            continue   # dòng trống
        where = f"dòng {r}"
        file = str(file or "").strip()
        if not file:
            errors.append(f"{where}: thiếu tên file ảnh"); continue
        if has_check_col and str(cell("da_kiem_tra") or "").strip() == "":
            errors.append(f"{where} ({file}): chưa đánh dấu x ở cột da_kiem_tra - hãy so với ảnh gốc rồi đánh dấu")
        d = to_date(dt)
        if d is None:
            errors.append(f"{where} ({file}): ngày '{dt}' phải dạng YYYY-MM-DD, ví dụ 2026-09-21")
        total_n, qty_n, price_n, amount_n = to_int(total), to_int(qty), to_int(price), to_int(amount)
        for label, val in (("total", total_n), ("qty", qty_n), ("price", price_n), ("amount", amount_n)):
            if val is None:
                errors.append(f"{where} ({file}): '{label}' phải là số")
        # store để trống là hợp lệ: hóa đơn không in tên cửa hàng, evaluate.py sẽ bỏ qua tiêu chí này
        if not str(name or "").strip():
            errors.append(f"{where} ({file}): thiếu tên sản phẩm")
        if None in (qty_n, price_n, amount_n):
            continue
        if qty_n * price_n != amount_n:
            warnings.append(f"{where} ({file}): SL x giá = {qty_n * price_n} nhưng thành tiền = {amount_n}")

        inv = invoices.setdefault(file, {"store": norm_store(store), "date": d, "total": total_n, "items": [], "row": r})
        # thông tin chung phải giống nhau ở mọi dòng của cùng một hóa đơn
        for label, cur, new in (("store", inv["store"], norm_store(store)), ("date", inv["date"], d), ("total", inv["total"], total_n)):
            if cur != new:
                errors.append(f"{where} ({file}): '{label}' khác với dòng đầu của hóa đơn này ('{cur}' và '{new}')")
        inv["items"].append({"name": str(name).strip(), "qty": qty_n, "price": price_n, "amount": amount_n})

    for file, inv in invoices.items():
        s = sum(i["amount"] for i in inv["items"])
        if inv["total"] is not None and s != inv["total"]:
            warnings.append(f"{file}: tổng các dòng ({s}) khác Tổng thanh toán ({inv['total']}) "
                            "- đúng nếu hóa đơn có giảm giá/VAT, còn không thì thiếu dòng sản phẩm?")
        if args.images and not os.path.exists(os.path.join(args.images, file)):
            warnings.append(f"{file}: không thấy file ảnh trong thư mục '{args.images}'")

    for e in errors:
        print("LỖI    ", e)
    for w in warnings:
        print("CẢNH BÁO", w)
    if errors:
        print(f"\nCó {len(errors)} lỗi, chưa ghi file. Sửa trong Excel rồi chạy lại.")
        sys.exit(1)

    data = {}
    if args.merge:
        with open(args.merge, encoding="utf-8") as fh:
            data.update(json.load(fh))
    for f, v in invoices.items():
        if f in data:
            warnings.append(f"{f}: đã có trong file gộp, được thay bằng bản mới")
        data[f] = build_record(v["store"], v["date"], v["total"], v["items"])
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    print(f"Đã ghi {args.out}: {len(data)} hóa đơn ({len(invoices)} từ Excel), "
          f"{sum(len(v['items']) for v in invoices.values())} dòng sản phẩm, {len(warnings)} cảnh báo.")
    no_store = sorted(f for f, v in invoices.items() if v["store"] is None)
    if no_store:
        print(f"{len(no_store)} hóa đơn không có tên cửa hàng (bỏ qua tiêu chí này khi chấm): {', '.join(no_store)}")


if __name__ == "__main__":
    main()
