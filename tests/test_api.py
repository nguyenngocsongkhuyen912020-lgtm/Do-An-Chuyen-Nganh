# -*- coding: utf-8 -*-
"""Kiểm thử API Flask với cơ sở dữ liệu tạm và OCR giả lập (không cần cài PaddleOCR).

Có thêm kiểm thử đăng ký / đăng nhập / đăng xuất và việc mỗi người dùng chỉ thấy hóa đơn của mình.
"""
import io
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config

TMP = Path(tempfile.mkdtemp())
config.DB_PATH = TMP / "test.db"
config.UPLOAD_DIR = TMP / "uploads"

import app as appmod            # noqa: E402
import ocr_engine               # noqa: E402
from ocr_engine import OcrItem  # noqa: E402

SAMPLE = ROOT / "sample_invoices" / "mau1_sieu_thi.png"
PASSWORD = "matkhau123"


def new_client(username=None):
    """Tạo một trình duyệt giả. Nếu có username thì đăng ký luôn (đăng ký xong tự đăng nhập)."""
    c = appmod.app.test_client()
    if username:
        r = c.post("/register", data={"username": username, "password": PASSWORD, "confirm": PASSWORD})
        assert r.status_code == 302, r.get_data(as_text=True)
    return c


def sample_invoice(store="Cửa hàng thử"):
    return {"store_name": store, "invoice_date": "2026-10-05", "total": 1000,
            "items": [{"name": "Món thử", "quantity": 1, "unit_price": 1000, "amount": 1000}]}


# Người dùng đầu tiên (đã đăng nhập) dùng cho các test API; `anon` là người chưa đăng nhập
client = new_client("tester")
anon = appmod.app.test_client()


def fake_ocr(_path):
    """Giả lập kết quả PaddleOCR: mỗi dòng gồm 2 ô (tên hàng ở trái, số liệu ở phải)."""
    rows = [("SIÊU THỊ MINI HẢI CHÂU", ""), ("Ngày: 05/10/2026", ""),
            ("Tên hàng", "SL Đơn giá Thành tiền"),
            ("Sữa tươi Vinamilk 1L", "2 32.000 64.000"), ("Bánh Oreo", "1 12.000 12.000"),
            ("Tổng cộng", "76.000")]
    items = []
    for i, (left, right) in enumerate(rows):
        y = 20 + i * 30
        items.append(OcrItem(left, 0.97, [[10, y], [200, y], [200, y + 20], [10, y + 20]]))
        if right:
            items.append(OcrItem(right, 0.95, [[300, y + 2], [500, y + 2], [500, y + 22], [300, y + 22]]))
    return items


ocr_engine.run_ocr = fake_ocr


def test_extract_and_crud_flow():
    with open(SAMPLE, "rb") as f:
        r = client.post("/api/extract", data={"image": (f, "hd.png")}, content_type="multipart/form-data")
    assert r.status_code == 200, r.get_json()
    data = r.get_json()
    assert data["store_name"] == "SIÊU THỊ MINI HẢI CHÂU"
    assert data["invoice_date"] == "2026-10-05"
    assert data["total"] == 76000 and len(data["items"]) == 2
    assert 0.9 < data["confidence"] < 1
    assert (config.UPLOAD_DIR / data["image_file"]).exists()

    # Lưu
    r = client.post("/api/invoices", json=data)
    assert r.status_code == 201
    inv_id = r.get_json()["id"]

    # Danh sách + tìm kiếm có dấu, không phân biệt hoa thường
    r = client.get("/api/invoices").get_json()
    assert r["summary"]["count"] == 1 and r["summary"]["sum_total"] == 76000
    assert len(client.get("/api/invoices?q=hải châu").get_json()["invoices"]) == 1
    assert len(client.get("/api/invoices?q=oreo").get_json()["invoices"]) == 1
    assert len(client.get("/api/invoices?q=không-có").get_json()["invoices"]) == 0
    assert len(client.get("/api/invoices?from=2026-11-01").get_json()["invoices"]) == 0

    # Xem chi tiết + sửa
    inv = client.get(f"/api/invoices/{inv_id}").get_json()
    assert len(inv["items"]) == 2
    inv["items"].append({"name": "Kẹo", "quantity": 1, "unit_price": 5000, "amount": 5000})
    inv["total"] = 81000
    assert client.put(f"/api/invoices/{inv_id}", json=inv).status_code == 200
    assert len(client.get(f"/api/invoices/{inv_id}").get_json()["items"]) == 3

    # Ảnh được phục vụ
    assert client.get(f"/uploads/{inv['image_file']}").status_code == 200
    assert client.get("/uploads/../app.py").status_code == 404

    # Xuất Excel
    r = client.get("/api/export.xlsx")
    assert r.status_code == 200 and r.data[:2] == b"PK"
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(r.data))
    assert wb.sheetnames == ["Hóa đơn", "Chi tiết sản phẩm"]
    assert wb["Chi tiết sản phẩm"].max_row == 4  # tiêu đề + 3 sản phẩm

    # Xóa (và xóa luôn ảnh)
    assert client.delete(f"/api/invoices/{inv_id}").status_code == 200
    assert client.get(f"/api/invoices/{inv_id}").status_code == 404
    assert not (config.UPLOAD_DIR / inv["image_file"]).exists()


def test_validation_errors():
    assert client.post("/api/extract").status_code == 400                                  # thiếu file
    r = client.post("/api/extract", data={"image": (io.BytesIO(b"x"), "a.txt")}, content_type="multipart/form-data")
    assert r.status_code == 400                                                           # sai định dạng
    assert client.post("/api/invoices", json={}).status_code == 400                       # hóa đơn trống
    assert client.post("/api/invoices", json={"store_name": "A", "invoice_date": "31-02-2026"}).status_code == 400
    assert client.get("/api/invoices/9999").status_code == 404
    assert client.delete("/api/invoices/9999").status_code == 404


def test_invalid_image_content_is_rejected():
    """File đuôi .png nhưng nội dung không phải ảnh -> báo lỗi rõ ràng, không treo."""
    ocr_engine.run_ocr = lambda p: (_ for _ in ()).throw(ValueError("File tải lên không phải là ảnh hợp lệ."))
    try:
        r = client.post("/api/extract", data={"image": (io.BytesIO(b"not an image"), "fake.png")},
                        content_type="multipart/form-data")
        assert r.status_code == 400 and "ảnh" in r.get_json()["error"]
        assert list(config.UPLOAD_DIR.glob("*")) == []   # file lỗi không bị giữ lại trên đĩa
    finally:
        ocr_engine.run_ocr = fake_ocr


def test_index_page():
    r = client.get("/")
    body = r.get_data(as_text=True)
    assert r.status_code == 200 and "Trích xuất hóa đơn" in body
    assert "tester" in body and "Đăng xuất" in body       # tên người dùng + nút đăng xuất
    assert client.get("/static/app.js").status_code == 200


# ------------------------------------------------------------------ Đăng nhập
def test_requires_login():
    """Chưa đăng nhập: trang chủ chuyển về /login, API và ảnh trả 401."""
    r = anon.get("/")
    assert r.status_code == 302 and r.headers["Location"].endswith("/login")
    assert anon.get("/api/invoices").status_code == 401
    assert anon.post("/api/invoices", json=sample_invoice()).status_code == 401
    assert anon.post("/api/extract").status_code == 401
    assert anon.get("/api/export.xlsx").status_code == 401
    assert anon.get("/uploads/" + "a" * 32 + ".png").status_code == 401
    assert anon.get("/login").status_code == 200 and "Đăng nhập" in anon.get("/login").get_data(as_text=True)
    assert anon.get("/register").status_code == 200


def test_register_login_logout():
    c = appmod.app.test_client()
    # Dữ liệu đăng ký không hợp lệ
    bad = [
        {"username": "ab", "password": PASSWORD, "confirm": PASSWORD},            # tên quá ngắn
        {"username": "có dấu", "password": PASSWORD, "confirm": PASSWORD},        # ký tự không hợp lệ
        {"username": "nguoidung1", "password": "123", "confirm": "123"},          # mật khẩu quá ngắn
        {"username": "nguoidung1", "password": PASSWORD, "confirm": "khac12345"}, # nhập lại không khớp
    ]
    for form in bad:
        assert c.post("/register", data=form).status_code == 400, form
    # Đăng ký đúng -> tự đăng nhập
    assert c.post("/register", data={"username": "nguoidung1", "password": PASSWORD,
                                     "confirm": PASSWORD}).status_code == 302
    assert c.get("/api/invoices").status_code == 200
    # Tên đăng nhập trùng (không phân biệt hoa thường)
    other = appmod.app.test_client()
    assert other.post("/register", data={"username": "NguoiDung1", "password": PASSWORD,
                                         "confirm": PASSWORD}).status_code == 400
    # Đăng xuất
    assert c.get("/logout").status_code == 302
    assert c.get("/api/invoices").status_code == 401
    # Đăng nhập sai / đúng
    assert c.post("/login", data={"username": "nguoidung1", "password": "sai-mat-khau"}).status_code == 401
    assert c.post("/login", data={"username": "khong-ton-tai", "password": PASSWORD}).status_code == 401
    assert c.post("/login", data={"username": "nguoidung1", "password": PASSWORD}).status_code == 302
    assert c.get("/api/invoices").status_code == 200


def test_password_is_hashed():
    """Mật khẩu không được lưu dạng chữ thường trong cơ sở dữ liệu."""
    import database as db
    user = db.get_user_by_username("tester")
    assert user is not None
    assert user["password_hash"] != PASSWORD and PASSWORD not in user["password_hash"]


def test_users_only_see_their_own_invoices():
    a = client                      # tester
    b = new_client("nguoidung2")
    inv_id = a.post("/api/invoices", json=sample_invoice("Cửa hàng của A")).get_json()["id"]
    try:
        # A thấy hóa đơn của mình
        assert a.get(f"/api/invoices/{inv_id}").status_code == 200
        assert any(i["id"] == inv_id for i in a.get("/api/invoices").get_json()["invoices"])
        # B không thấy, không sửa, không xóa được hóa đơn của A
        assert b.get("/api/invoices").get_json()["invoices"] == []
        assert b.get(f"/api/invoices/{inv_id}").status_code == 404
        assert b.put(f"/api/invoices/{inv_id}", json=sample_invoice("B sửa trộm")).status_code == 404
        assert b.delete(f"/api/invoices/{inv_id}").status_code == 404
        assert a.get(f"/api/invoices/{inv_id}").get_json()["store_name"] == "Cửa hàng của A"
        # Xuất Excel của B không chứa hóa đơn của A
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(b.get("/api/export.xlsx").data))
        assert wb["Hóa đơn"].max_row == 1 and wb["Chi tiết sản phẩm"].max_row == 1
    finally:
        a.delete(f"/api/invoices/{inv_id}")
