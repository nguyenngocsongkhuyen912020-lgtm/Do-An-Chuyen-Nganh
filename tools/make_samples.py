# -*- coding: utf-8 -*-
"""Tạo một vài ảnh hóa đơn mẫu (tổng hợp) để demo và kiểm thử hệ thống.

Chạy:  python tools/make_samples.py
Kết quả nằm trong thư mục sample_invoices/. Khi làm đồ án, bạn nên chụp thêm hóa đơn thật
(siêu thị, quán cà phê, cửa hàng tiện lợi...) để đánh giá hệ thống đáng tin cậy hơn.
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "sample_invoices"
FONT_CANDIDATES = [
    "C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/cour.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/System/Library/Fonts/Menlo.ttc",
]
BOLD_CANDIDATES = [
    "C:/Windows/Fonts/consolab.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
]


def load_font(cands, size):
    for c in cands:
        if Path(c).exists():
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


def render(name, lines, width=58):
    """lines: list[(text, style)] với style 'c' = căn giữa, 'l' = trái, 'b' = đậm giữa."""
    font, bold = load_font(FONT_CANDIDATES, 22), load_font(BOLD_CANDIDATES, 24)
    lh, pad = 34, 40
    char_w = font.getlength("M")
    w = int(char_w * width + pad * 2)
    h = lh * len(lines) + pad * 2
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)
    y = pad
    for text, style in lines:
        f = bold if style == "b" else font
        if style in ("c", "b"):
            x = (w - f.getlength(text)) / 2
        else:
            x = pad
        d.text((x, y), text, font=f, fill="black")
        y += lh
    OUT.mkdir(exist_ok=True)
    img.save(OUT / name)
    print("Đã tạo", OUT / name)


def row(name, qty, price, amount, w=58):
    right = f"{qty:>3} {price:>9} {amount:>10}"
    return name[: w - len(right) - 1].ljust(w - len(right)) + right


def row2(name, amount, qty, w=58):
    right = f"{qty:>3} {amount:>10}"
    return name[: w - len(right) - 1].ljust(w - len(right)) + right


def lr(left, right, w=58):
    return left + right.rjust(w - len(left))


def main():
    render("mau1_sieu_thi.png", [
        ("SIÊU THỊ MINI HẢI CHÂU", "b"),
        ("ĐC: 123 Nguyễn Văn Linh, Đà Nẵng", "c"),
        ("ĐT: 0236 3888 999", "c"),
        ("", "l"),
        ("HÓA ĐƠN BÁN LẺ", "b"),
        ("Ngày: 05/10/2026  14:35", "l"),
        ("Thu ngân: Lan", "l"),
        ("-" * 58, "l"),
        (row("Tên hàng", "SL", "Đơn giá", "Thành tiền"), "l"),
        ("-" * 58, "l"),
        (row("Sữa tươi Vinamilk 1L", 2, "32.000", "64.000"), "l"),
        (row("Mì Hảo Hảo tôm chua cay", 5, "4.500", "22.500"), "l"),
        (row("Nước suối Aquafina 500ml", 3, "6.000", "18.000"), "l"),
        (row("Bánh Oreo", 1, "12.000", "12.000"), "l"),
        ("-" * 58, "l"),
        (lr("Tổng cộng:", "116.500"), "l"),
        (lr("Tiền khách đưa:", "150.000"), "l"),
        (lr("Tiền thừa:", "33.500"), "l"),
        ("", "l"),
        ("Cảm ơn quý khách!", "c"),
    ])
    render("mau2_tien_loi.png", [
        ("CỬA HÀNG TIỆN LỢI 24H", "b"),
        ("Số 45 Lê Duẩn, Hải Châu", "c"),
        ("Ngày 12/09/2026  08:20", "c"),
        ("-" * 58, "l"),
        ("Bánh mì thịt nướng", "l"),
        (lr("  2 x 25.000", "50.000"), "l"),
        ("Cà phê sữa đá", "l"),
        (lr("  1 x 29.000", "29.000"), "l"),
        ("Nước cam ép Twister", "l"),
        (lr("  2 x 12.000", "24.000"), "l"),
        ("-" * 58, "l"),
        (lr("TỔNG THANH TOÁN", "103.000"), "l"),
        (lr("Tiền mặt", "103.000"), "l"),
    ])
    render("mau3_ca_phe.png", [
        ("QUÁN CÀ PHÊ GÓC PHỐ", "b"),
        ("Hotline: 0905 123 456", "c"),
        ("Ngày 05 tháng 10 năm 2026", "c"),
        ("-" * 58, "l"),
        (row2("STT Tên SP", "T.Tiền", "SL"), "l"),
        (row2("1 Trà đào cam sả", "90.000", 2), "l"),
        (row2("2 Bạc xỉu", "35.000", 1), "l"),
        (row2("3 Bánh tiramisu", "45.000", 1), "l"),
        ("-" * 58, "l"),
        (lr("Cộng tiền hàng:", "170.000"), "l"),
        (lr("VAT 8%:", "13.600"), "l"),
        (lr("Tổng thanh toán:", "183.600"), "l"),
    ])
    render("mau4_tap_hoa.png", [
        ("TẠP HÓA BA LÊ", "b"),
        ("ĐT: 0914 555 777", "c"),
        ("Ngày: 2026-09-28", "c"),
        ("-" * 58, "l"),
        (row("Tên hàng", "SL", "Đ.Giá", "T.Tiền"), "l"),
        (row("Gạo ST25 (kg)", 5, "28.000", "140.000"), "l"),
        (row("Dầu ăn Simply 1L", 1, "62.000", "62.000"), "l"),
        (row("Nước mắm Nam Ngư", 2, "38.000", "76.000"), "l"),
        (row("Trứng gà (vỉ 10)", 2, "35.000", "70.000"), "l"),
        ("-" * 58, "l"),
        (lr("TỔNG CỘNG", "348.000"), "l"),
    ])


if __name__ == "__main__":
    sys.exit(main())
