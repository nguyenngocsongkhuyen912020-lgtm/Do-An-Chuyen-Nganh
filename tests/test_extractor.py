# -*- coding: utf-8 -*-
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from extractor import extract_from_lines, find_date, parse_money


def test_parse_money():
    assert parse_money("25.000") == 25000
    assert parse_money("1,250,000") == 1250000
    assert parse_money("8000") == 8000


def test_dates():
    assert find_date(["Ngày: 05/10/2026 14:35"]) == "2026-10-05"
    assert find_date(["Date 2026-09-15"]) == "2026-09-15"
    assert find_date(["Ngày 05 tháng 10 năm 2026"]) == "2026-10-05"
    assert find_date(["12-03-26"]) == "2026-03-12"
    assert find_date(["SĐT: 0905.123.456"]) is None
    assert find_date(["31/02/2026"]) is None


def test_single_line_items():
    lines = [
        "SIÊU THỊ MINI HẢI CHÂU",
        "ĐC: 123 Nguyễn Văn Linh, Đà Nẵng",
        "ĐT: 0236.3888.999",
        "HÓA ĐƠN BÁN LẺ",
        "Ngày: 05/10/2026 14:35",
        "Tên hàng SL Đơn giá Thành tiền",
        "Sữa tươi Vinamilk 1L 2 32.000 64.000",
        "Mì Hảo Hảo tôm chua cay 5 4.500 22.500",
        "Nước suối Aquafina 500ml 3 6.000 18.000",
        "Tổng cộng 104.500",
        "Tiền khách đưa 150.000",
        "Tiền thừa 45.500",
    ]
    r = extract_from_lines(lines)
    assert r["store_name"] == "SIÊU THỊ MINI HẢI CHÂU"
    assert r["invoice_date"] == "2026-10-05"
    assert len(r["items"]) == 3
    assert r["items"][0] == {"name": "Sữa tươi Vinamilk 1L", "quantity": 2, "unit_price": 32000,
                             "amount": 64000, "needs_review": False}
    assert r["total"] == 104500
    assert r["warnings"] == []


def test_two_line_items_with_x():
    lines = [
        "CỬA HÀNG TIỆN LỢI 24H",
        "Ngày 12/09/2026",
        "Bánh mì thịt nướng",
        "2 x 25.000 50.000",
        "Cà phê sữa đá",
        "1 x 29.000 29.000",
        "TỔNG THANH TOÁN 79.000",
    ]
    r = extract_from_lines(lines)
    assert [i["name"] for i in r["items"]] == ["Bánh mì thịt nướng", "Cà phê sữa đá"]
    assert r["items"][0]["quantity"] == 2 and r["items"][0]["unit_price"] == 25000
    assert r["total"] == 79000


def test_qty_and_amount_only_with_vat():
    lines = [
        "Quán Cà Phê Góc Phố",
        "Ngày 05 tháng 10 năm 2026",
        "STT Tên SP SL T.Tiền",
        "1 Trà đào cam sả 2 90.000",
        "2 Bạc xỉu 1 35.000",
        "Cộng tiền hàng 125.000",
        "VAT 8% 10.000",
        "Tổng thanh toán 135.000",
    ]
    r = extract_from_lines(lines)
    assert [i["name"] for i in r["items"]] == ["Trà đào cam sả", "Bạc xỉu"]
    assert r["items"][0]["unit_price"] == 45000
    assert r["total"] == 135000          # ưu tiên "Tổng thanh toán"
    assert any("khác" in w for w in r["warnings"])  # VAT làm lệch tổng dòng -> cảnh báo


def test_currency_suffix_and_mismatch_flag():
    lines = ["TẠP HÓA BA LÊ", "Bút bi Thiên Long 3 5.000đ 20.000đ", "Tổng cộng 20.000đ"]
    r = extract_from_lines(lines)
    assert r["items"][0]["needs_review"] is True   # 3 x 5.000 != 20.000
    assert r["total"] == 20000


def test_fallback_total_when_no_keyword():
    r = extract_from_lines(["Cửa hàng A", "Kem ốc quế 2 15.000 30.000", "Xúc xích 1 20.000 20.000"])
    assert r["total"] == 30000
    assert any("lớn nhất" in w for w in r["warnings"])


def test_empty():
    r = extract_from_lines([])
    assert r["items"] == [] and r["total"] == 0 and r["store_name"] == ""


def test_no_diacritics_and_ocr_noise():
    """OCR mất dấu / đọc sai nguyên âm vẫn phải nhận ra từ khóa."""
    lines = [
        "SIEU THI MINI HAI CHAU",
        "DT: 0236 3888 999",
        "Ngay: 05/10/2026 14:35",
        "Ten hang SL Don gia Thanh tien",
        "Sua tuoi Vinamilk 1L 2 32.000 64.000",
        "Banh Oreo 1 12.000 12.000",
        "Teng cong 76.000",
        "Tien khach dua 100.000",
    ]
    r = extract_from_lines(lines)
    assert r["store_name"] == "SIEU THI MINI HAI CHAU"
    assert len(r["items"]) == 2          # không lẫn dòng điện thoại / tổng cộng
    assert r["total"] == 76000
    assert r["warnings"] == []


def test_date_with_ocr_garbage_between():
    assert find_date(["Ngay 05 thang 10 nam 1 2026"]) == "2026-10-05"


def test_spaces_inside_numbers():
    lines = ["TAP HOA BA LE", "Ngay 28/09/2026", "Ten hang SL Don gia T.Tien", "Gao ST25 (kg) 5 28.000 140 . 000",
             "Dau an 1 62.000 62.000", "TONG CONG 202 .000"]
    r = extract_from_lines(lines)
    assert r["items"][0]["amount"] == 140000
    assert r["total"] == 202000 and r["warnings"] == []


def test_phone_regex_does_not_eat_money():
    from extractor import PHONE
    assert PHONE.search("ĐT: 0236 3888 999") and PHONE.search("Tel 0905.123.456")
    assert not PHONE.search("Gạo 5 28.000 140.000")
    assert not PHONE.search("Tổng 1.000.000")
