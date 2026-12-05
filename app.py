# -*- coding: utf-8 -*-
"""Backend Flask: API trích xuất hóa đơn bằng OCR + quản lý dữ liệu + giao diện web + đăng nhập."""
import os
os.environ["FLAGS_use_onednn"] = "0"
import io
import re
import secrets
import threading
import time
import uuid
from datetime import date
from functools import wraps
from pathlib import Path

from flask import (Flask, jsonify, redirect, render_template, request, send_file,
                   send_from_directory, session, url_for)
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from werkzeug.security import check_password_hash, generate_password_hash

import config
import database as db
import extractor
import ocr_engine

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = config.MAX_UPLOAD_MB * 1024 * 1024
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
db.init_db()


def _load_secret_key():
    """Khóa bí mật để ký cookie đăng nhập. Lấy từ biến môi trường SECRET_KEY, nếu không có thì
    tạo một lần và lưu vào data/secret_key.txt (để khởi động lại web vẫn còn đăng nhập)."""
    env = os.environ.get("SECRET_KEY")
    if env:
        return env
    key_file = config.DB_PATH.parent / "secret_key.txt"
    if key_file.exists():
        key = key_file.read_text(encoding="utf-8").strip()
        if key:
            return key
    key = secrets.token_hex(32)
    key_file.write_text(key, encoding="utf-8")
    return key


app.secret_key = _load_secret_key()

SAFE_FILENAME = re.compile(r"^[0-9a-f]{32}\.(jpg|jpeg|png|bmp|webp)$")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.]{3,30}$")


# ------------------------------------------------------------------ Tiện ích
def error(message, status=400):
    return jsonify({"error": message}), status


def _num(value, default=0.0):
    try:
        v = float(value)
        return v if v == v and v not in (float("inf"), float("-inf")) else default
    except (TypeError, ValueError):
        return default


def clean_invoice(payload):
    """Kiểm tra và chuẩn hóa dữ liệu hóa đơn gửi lên. Trả về (dữ liệu, lỗi)."""
    if not isinstance(payload, dict):
        return None, "Dữ liệu không hợp lệ."
    store = str(payload.get("store_name") or "").strip()[:200]
    inv_date = str(payload.get("invoice_date") or "").strip() or None
    if inv_date:
        try:
            date.fromisoformat(inv_date)
        except ValueError:
            return None, "Ngày lập không hợp lệ (định dạng đúng: năm-tháng-ngày)."
    items = []
    for it in payload.get("items") or []:
        name = str(it.get("name") or "").strip()[:200]
        if not name:
            continue
        qty = max(_num(it.get("quantity"), 1), 0)
        price = max(_num(it.get("unit_price")), 0)
        amount = _num(it.get("amount"), qty * price)
        items.append({"name": name, "quantity": qty, "unit_price": price, "amount": max(amount, 0)})
    if not store and not items:
        return None, "Hóa đơn trống: hãy nhập tên cửa hàng hoặc ít nhất một sản phẩm."
    total = max(_num(payload.get("total"), sum(i["amount"] for i in items)), 0)
    image = payload.get("image_file")
    if image and not SAFE_FILENAME.match(str(image)):
        image = None
    conf = payload.get("confidence")
    return {
        "store_name": store, "invoice_date": inv_date, "items": items, "total": total,
        "image_file": image, "raw_text": str(payload.get("raw_text") or "")[:20000],
        "confidence": _num(conf, None) if conf is not None else None,
    }, None


def cleanup_uploads(max_age_hours=24):
    """Xóa ảnh tải lên nhưng chưa được lưu vào hóa đơn nào (quá 24 giờ)."""
    keep = db.referenced_images()
    limit = time.time() - max_age_hours * 3600
    for f in config.UPLOAD_DIR.iterdir():
        if f.is_file() and f.name not in keep and f.suffix.lower() in config.ALLOWED_EXT \
                and f.stat().st_mtime < limit:
            f.unlink(missing_ok=True)


def summary_of(rows):
    total = sum(r["total"] for r in rows)
    return {"count": len(rows), "sum_total": total, "avg_total": total / len(rows) if rows else 0}


# ------------------------------------------------------------------ Đăng nhập
def login_required(view):
    """Chưa đăng nhập: trang web -> chuyển về trang đăng nhập; API và ảnh -> trả lỗi 401."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        uid = session.get("user_id")
        if not uid or db.get_user_by_id(uid) is None:
            session.clear()
            if request.path.startswith("/api/") or request.path.startswith("/uploads/"):
                return error("Vui lòng đăng nhập.", 401)
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def _uid():
    return session["user_id"]


def _start_session(user):
    session.clear()
    session["user_id"] = user["id"]
    session["username"] = user["username"]


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for("index"))
    if request.method == "GET":
        return render_template("register.html", error=None, username="")
    username = (request.form.get("username") or "").strip()
    password = request.form.get("password") or ""
    confirm = request.form.get("confirm") or ""
    msg = None
    if not USERNAME_RE.match(username):
        msg = "Tên đăng nhập gồm 3-30 ký tự: chữ không dấu, số, dấu gạch dưới hoặc dấu chấm."
    elif len(password) < 6:
        msg = "Mật khẩu phải có ít nhất 6 ký tự."
    elif len(password) > 128:
        msg = "Mật khẩu quá dài (tối đa 128 ký tự)."
    elif password != confirm:
        msg = "Mật khẩu nhập lại không khớp."
    if msg:
        return render_template("register.html", error=msg, username=username), 400
    user_id = db.create_user(username, generate_password_hash(password))
    if user_id is None:
        return render_template("register.html", error="Tên đăng nhập đã tồn tại.", username=username), 400
    _start_session({"id": user_id, "username": username})
    return redirect(url_for("index"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("index"))
    if request.method == "GET":
        return render_template("login.html", error=None, username="")
    username = (request.form.get("username") or "").strip()
    password = request.form.get("password") or ""
    user = db.get_user_by_username(username)
    if user is None or not check_password_hash(user["password_hash"], password):
        return render_template("login.html", error="Sai tên đăng nhập hoặc mật khẩu.", username=username), 401
    _start_session(user)
    return redirect(url_for("index"))


@app.route("/logout", methods=["GET", "POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


# ------------------------------------------------------------------ Trang chủ & file ảnh
@app.route("/")
@login_required
def index():
    return render_template("index.html", username=session.get("username", ""))


@app.route("/uploads/<path:filename>")
@login_required
def uploaded_file(filename):
    if not SAFE_FILENAME.match(filename):
        return error("Không tìm thấy ảnh.", 404)
    return send_from_directory(config.UPLOAD_DIR, filename)


# ------------------------------------------------------------------ API: trích xuất
@app.post("/api/extract")
@login_required
def api_extract():
    file = request.files.get("image")
    if file is None or not file.filename:
        return error("Vui lòng chọn một ảnh hóa đơn.")
    ext = Path(file.filename).suffix.lower()
    if ext not in config.ALLOWED_EXT:
        return error("Chỉ hỗ trợ ảnh định dạng: " + ", ".join(sorted(config.ALLOWED_EXT)))

    filename = f"{uuid.uuid4().hex}{'.jpg' if ext == '.jpeg' else ext}"
    path = config.UPLOAD_DIR / filename
    file.save(path)
    try:
        started = time.time()
        ocr_items = ocr_engine.run_ocr(path)
        result = extractor.extract_invoice(ocr_items)
        result["processing_time"] = round(time.time() - started, 2)
    except ValueError as e:
        path.unlink(missing_ok=True)
        return error(str(e))
    except Exception as e:  # noqa: BLE001
        path.unlink(missing_ok=True)
        app.logger.exception("Lỗi OCR")
        return error(f"Lỗi khi nhận dạng ảnh: {e}", 500)
    result["image_file"] = filename
    return jsonify(result)


# ------------------------------------------------------------------ API: hóa đơn (mỗi người chỉ thấy hóa đơn của mình)
@app.get("/api/invoices")
@login_required
def api_list():
    rows = db.list_invoices(request.args.get("q", ""), request.args.get("from") or None,
                            request.args.get("to") or None, user_id=_uid())
    return jsonify({"invoices": rows, "summary": summary_of(rows)})


@app.post("/api/invoices")
@login_required
def api_create():
    data, err = clean_invoice(request.get_json(silent=True))
    if err:
        return error(err)
    return jsonify({"id": db.create_invoice(data, user_id=_uid())}), 201


@app.get("/api/invoices/<int:invoice_id>")
@login_required
def api_get(invoice_id):
    inv = db.get_invoice(invoice_id, user_id=_uid())
    return jsonify(inv) if inv else error("Không tìm thấy hóa đơn.", 404)


@app.put("/api/invoices/<int:invoice_id>")
@login_required
def api_update(invoice_id):
    data, err = clean_invoice(request.get_json(silent=True))
    if err:
        return error(err)
    return jsonify({"id": invoice_id}) if db.update_invoice(invoice_id, data, user_id=_uid()) \
        else error("Không tìm thấy hóa đơn.", 404)


@app.delete("/api/invoices/<int:invoice_id>")
@login_required
def api_delete(invoice_id):
    found, image = db.delete_invoice(invoice_id, user_id=_uid())
    if not found:
        return error("Không tìm thấy hóa đơn.", 404)
    if image and SAFE_FILENAME.match(image):
        (config.UPLOAD_DIR / image).unlink(missing_ok=True)
    return jsonify({"deleted": invoice_id})


# ------------------------------------------------------------------ API: xuất Excel
@app.get("/api/export.xlsx")
@login_required
def api_export():
    rows = db.list_invoices(request.args.get("q", ""), request.args.get("from") or None,
                            request.args.get("to") or None, user_id=_uid())
    items = db.items_for_export([r["id"] for r in rows], user_id=_uid())
    by_id = {r["id"]: r for r in rows}

    wb = Workbook()
    ws1 = wb.active
    ws1.title = "Hóa đơn"
    ws1.append(["Mã HĐ", "Cửa hàng", "Ngày lập", "Số mặt hàng", "Tổng tiền (VNĐ)"])
    for r in rows:
        ws1.append([r["id"], r["store_name"], r["invoice_date"] or "", r["item_count"], r["total"]])
    ws2 = wb.create_sheet("Chi tiết sản phẩm")
    ws2.append(["Mã HĐ", "Cửa hàng", "Ngày lập", "Tên sản phẩm", "Số lượng", "Đơn giá", "Thành tiền"])
    for it in items:
        inv = by_id[it["invoice_id"]]
        ws2.append([it["invoice_id"], inv["store_name"], inv["invoice_date"] or "",
                    it["name"], it["quantity"], it["unit_price"], it["amount"]])

    header_fill = PatternFill("solid", fgColor="1F6FEB")
    for ws, money_cols in ((ws1, (5,)), (ws2, (6, 7))):
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center")
        for col in range(1, ws.max_column + 1):
            width = max(len(str(c.value or "")) for c in ws[get_column_letter(col)]) + 3
            ws.column_dimensions[get_column_letter(col)].width = min(max(width, 10), 50)
        for col in money_cols:
            for c in ws[get_column_letter(col)][1:]:
                c.number_format = "#,##0"
        ws.freeze_panes = "A2"

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, as_attachment=True, download_name=f"hoa_don_{date.today().isoformat()}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ------------------------------------------------------------------ Xử lý lỗi chung
@app.errorhandler(413)
def too_large(_e):
    return error(f"Ảnh quá lớn (tối đa {config.MAX_UPLOAD_MB} MB).", 413)


@app.errorhandler(404)
def not_found(_e):
    return error("Không tìm thấy.", 404)


# ------------------------------------------------------------------ Chạy ứng dụng
if __name__ == "__main__":
    cleanup_uploads()
    # Nạp sẵn mô hình OCR ở luồng nền để lần nhận dạng đầu tiên nhanh hơn
    threading.Thread(target=lambda: ocr_engine.get_engine(), daemon=True).start()
    print(f"\n=> Mở trình duyệt tại: http://{config.HOST}:{config.PORT}\n")
    app.run(host=config.HOST, port=config.PORT, debug=False, threaded=True)
