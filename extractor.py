# -*- coding: utf-8 -*-
"""Trích xuất thông tin hóa đơn bán lẻ từ kết quả OCR.

Quy trình:
    OcrItem (văn bản + toạ độ)  ->  gom thành từng dòng  ->  tìm các trường:
    tên cửa hàng, ngày lập, danh sách sản phẩm (tên, SL, đơn giá, thành tiền), tổng tiền.

Phương pháp: dùng luật (rule-based) + biểu thức chính quy (regex), phù hợp với phạm vi đồ án.
"""
import re
import statistics
import unicodedata
from datetime import date

LETTER = re.compile(r"[^\W\d_]")  # một chữ cái bất kỳ (kể cả tiếng Việt có dấu)

# Một số: 25.000 | 1,250,000 | 2 | 0.5
NUM = r"\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?"
# Số tiền: có dấu phân cách hàng nghìn hoặc từ 4 chữ số trở lên
MONEY_RE = re.compile(r"(?<![\d.,])(\d{1,3}(?:[.,]\d{3})+|\d{4,})(?!\d)")


# ====================================================================== Tiện ích
def parse_money(token):
    """'25.000' -> 25000 ; '1,250,000' -> 1250000"""
    return int(re.sub(r"[.,]", "", token))


def parse_qty(token):
    """'2' -> 2 ; '0,5' -> 0.5"""
    token = token.replace(",", ".")
    value = float(token)
    return int(value) if value.is_integer() else value


def fold(s):
    """Bỏ dấu tiếng Việt + chữ thường: 'Tổng cộng' -> 'tong cong'.
    Dùng để so khớp từ khóa, nhờ đó OCR đọc sai/mất dấu vẫn nhận ra được."""
    s = unicodedata.normalize("NFD", s.lower().replace("đ", "d"))
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")


# "tổng"/"cộng" hay bị OCR đọc nhầm nguyên âm (o <-> e) nên cho phép cả hai
T, C = r"t[oe]ng", r"c[oe]ng"
PHONE = re.compile(r"(?<![\d.,])0\d{2,3}[\s.\-]?\d{3,4}[\s.\-]?\d{3,4}(?!\d)")


def _letters(s):
    return len(LETTER.findall(s))


def _normalize(line):
    """Chuẩn hóa một dòng để dễ tách số: bỏ ký hiệu tiền tệ, dấu 'x' giữa các số, dấu chấm dẫn..."""
    s = line.replace("×", "x").replace("₫", "đ").replace("|", " ")
    s = re.sub(r"\.{2,}", " ", s)
    s = re.sub(r"(?<=\d)\s*([.,])\s*(?=\d{3}(?!\d))", r"\1", s)   # "140 . 000" -> "140.000" (OCR chèn dấu cách)
    s = re.sub(r"(?<=\d)\s*[xX*]\s*(?=\d)", " ", s)          # "2 x 25.000" -> "2 25.000"
    s = re.sub(r"(?<=\d)\s?(?:đ|vnđ|vnd|d)(?=\s|$)", "", s, flags=re.I)  # "50.000đ" -> "50.000"
    return re.sub(r"\s+", " ", s).strip()


# ====================================================================== Gom dòng
def _estimate_slope(items):
    """Độ nghiêng của ảnh (dy/dx) ước lượng từ cạnh trên của các ô chữ dài. 0 nếu ảnh gần như thẳng."""
    slopes = []
    for it in items:
        try:
            (x0, y0), (x1, y1) = it.box[0][:2], it.box[1][:2]
        except (TypeError, IndexError, ValueError):
            continue
        if x1 - x0 >= 80:
            slopes.append((y1 - y0) / (x1 - x0))
    if len(slopes) < 5:
        return 0.0
    sl = statistics.median(slopes)
    return sl if 0.006 <= abs(sl) <= 0.08 else 0.0


def _order_row(row):
    """Sắp các ô trong một hàng từ trái sang phải. Riêng các ô chồng lên nhau theo chiều ngang nhưng lệch nhau theo chiều dọc
    (tên hàng bị xuống dòng, dòng dưới bắt đầu gần cùng mép trái) thì dòng trên đứng trước,
    nếu không "BÚT GEL - AG104 -" + "ĐỎ-(CÂY)" sẽ bị ghép ngược thành "ĐỎ-(CÂY) BÚT GEL - AG104"."""
    row = sorted(row, key=lambda b: b["x"])
    out, used = [], [False] * len(row)
    for i, b in enumerate(row):
        if used[i]:
            continue
        group = [b]
        used[i] = True
        for j in range(i + 1, len(row)):
            if used[j]:
                continue
            c = row[j]
            overlap = min(b["x2"], c["x2"]) - max(b["x"], c["x"])
            narrow = min(b["x2"] - b["x"], c["x2"] - c["x"])
            if narrow > 0 and overlap >= 0.5 * narrow and abs(c["yc"] - b["yc"]) > 0.3 * max(b["h"], c["h"]):
                group.append(c)
                used[j] = True
        group.sort(key=lambda g: g["yc"])
        out.extend(group)
    return out


def group_lines_y(items):
    """Gom các ô văn bản OCR nằm cùng hàng ngang thành từng dòng (trên -> dưới, trái -> phải).
    Trả về (danh_sách_dòng, danh_sách_toạ_độ_y_của_từng_dòng).
    Ảnh chụp nghiêng làm chữ bên phải thấp (hoặc cao) hơn bên trái, nên toạ độ y được bù theo góc nghiêng
    trước khi gom, nếu không tên hàng và số liệu cùng hàng sẽ bị tách sang hai dòng."""
    if not items:
        return [], []
    slope = _estimate_slope(items)
    boxes = []
    for it in items:
        ys = [p[1] for p in it.box]
        xs = [p[0] for p in it.box]
        yc = sum(ys) / len(ys) - slope * (sum(xs) / len(xs))
        boxes.append({"text": it.text.strip(), "yc": yc,
                      "h": max(ys) - min(ys), "x": min(xs), "x2": max(xs)})
    boxes = [b for b in boxes if b["text"]]
    if not boxes:
        return [], []
    boxes.sort(key=lambda b: b["yc"])
    med_h = statistics.median(b["h"] for b in boxes) or 10
    threshold = 0.6 * med_h

    rows, current, cur_y = [], [boxes[0]], boxes[0]["yc"]
    for b in boxes[1:]:
        if abs(b["yc"] - cur_y) <= threshold:
            current.append(b)
            cur_y = sum(x["yc"] for x in current) / len(current)
        else:
            rows.append(current)
            current, cur_y = [b], b["yc"]
    rows.append(current)
    lines = [" ".join(b["text"] for b in _order_row(r)) for r in rows]
    line_ys = [sum(b["yc"] for b in r) / len(r) for r in rows]
    return lines, line_ys


def group_lines(items):
    return group_lines_y(items)[0]


# ====================================================================== Ngày lập
def _valid_date(y, m, d):
    try:
        dt = date(y, m, d)
    except ValueError:
        return None
    if 2000 <= y <= date.today().year + 1:
        return dt.isoformat()
    return None


def find_date(lines):
    """Trả về ngày dạng YYYY-MM-DD hoặc None."""
    patterns = [
        # ngày 05 tháng 10 năm 2026  (cho phép dấu chấm/gạch/khoảng trắng xen giữa, vd "ngày 02...tháng.....10.......năm...2026")
        (re.compile(r"ngay[\W_]*(\d{1,2})[\W_]*(?:t?hang|th)[\W_]*(\d{1,2}).*?(?<!\d)(\d{4})(?!\d)"), "dmy"),
        # OCR đọc sai chữ "ngày" (vd "mgày") nhưng vẫn còn "05 tháng .5 năm 2026": neo vào từ "tháng" đầy đủ
        (re.compile(r"(?<!\d)(\d{1,2})[\W_]*t?hang[\W_]*(\d{1,2}).*?(?<!\d)(\d{4})(?!\d)"), "dmy"),
        # 05/10/2026 , 05-10-26 , 05.10.2026
        (re.compile(r"(?<!\d)(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4}|\d{2})(?!\d)"), "dmy"),
        # 2026-10-05
        (re.compile(r"(?<!\d)(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})(?!\d)"), "ymd"),
    ]
    for raw in lines:
        line = fold(raw)
        if re.search(r"(sdt|\bdt\b|\btel\b|hotline|mst)", line):
            continue
        for regex, order in patterns:
            for m in regex.finditer(line):
                a, b, c = (int(g) for g in m.groups())
                if order == "dmy":
                    d, mo, y = a, b, (c + 2000 if c < 100 else c)
                else:
                    y, mo, d = a, b, c
                iso = _valid_date(y, mo, d)
                if iso:
                    return iso
    return None


DATE_ANY = re.compile(r"(?<!\d)\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}(?!\d)|(?<!\d)\d{4}[/\-.]\d{1,2}[/\-.]\d{1,2}(?!\d)")


# ====================================================================== Tên cửa hàng
# (Các biểu thức dưới đây viết dạng KHÔNG DẤU vì được so khớp trên văn bản đã qua fold())
META_WORDS = re.compile(
    r"(hoa\s*don|phieu|\bbill\b|receipt|invoice|dia\s*chi|d/c|\bdc\b|\bdt\b|sdt|\btel\b|hotline|"
    r"\bmst\b|ma\s*so\s*thue|www|http|@|\bngay\b|\bdate\b|so\s*hd|\bpos\b|\bquay\b|thu\s*ngan|\bgio\b|\bvat\b|gtgt|"
    r"\bstt\b|ten\s*mon|don\s*gia|thanh\s*tien|\bma\s*hd\b|\bban\b|\bgio\s*(vao|ra)\b)")
TIME_RE = re.compile(r"\d{1,2}:\d{2}")
ADDRESS_RE = re.compile(r"(dia\s*chi|\bd/c\b|\bdc\b)")
STORE_WORDS = re.compile(
    r"(cua\s*hang|sieu\s*thi|cong\s*ty|\bcty\b|tap\s*hoa|nha\s*hang|\bquan\b|coffee|ca\s*phe|cafe|"
    r"\bshop\b|mart|\bstore\b|tiem|bach\s*hoa|tien\s*loi|circle\s*k|winmart|co\.?op|gs25|family\s*mart|"
    r"ministop|highlands|phuc\s*long|bakery|pharmacy|nha\s*thuoc)")


def find_store_name(lines):
    """Chọn dòng phù hợp nhất làm tên cửa hàng.
    Ứng viên: ~8 dòng đầu, và dòng nằm ngay trên dòng "Địa chỉ" (VD hóa đơn quán cà phê để tên ở cuối)."""
    folded = [fold(l) for l in lines]
    above_address = {i for i in range(len(lines) - 1) if ADDRESS_RE.search(folded[i + 1])}
    best, best_score = "", -1
    for idx, line in enumerate(lines):
        if idx >= 8 and idx not in above_address:
            continue
        s = line.strip()
        if PHONE.search(s):
            s_np = re.sub(r"\s+", " ", PHONE.sub(" ", s)).strip(" -.,:")   # "0905.630.181 CTY TNHH MAI" -> "CTY TNHH MAI"
            if _letters(s_np) >= 3 and not any(ch.isdigit() for ch in s_np):
                s = s_np
                nxt = lines[idx + 1].strip() if idx + 1 < len(lines) else ""
                if (nxt and _letters(nxt) >= 2 and not any(ch.isdigit() for ch in nxt) and len(nxt.split()) <= 3
                        and not META_WORDS.search(folded[idx + 1])
                        and sum(ch.isupper() for ch in nxt) / max(_letters(nxt), 1) > 0.7):
                    s = s + " " + nxt                                        # tên bị xuống dòng: "... MAI" / "HỘI AN"
        f = fold(s)
        letters = _letters(s)
        if (letters < 3 or META_WORDS.search(f) or DATE_ANY.search(s) or PHONE.search(s)
                or TIME_RE.search(s) or ADDRESS_RE.search(f)):
            continue
        digits = sum(ch.isdigit() for ch in s)
        if digits > letters:
            continue
        score = max(8 - idx, 0)  # dòng càng gần đầu càng ưu tiên
        if idx in above_address:
            score += 5           # dòng ngay trên địa chỉ rất có khả năng là tên cửa hàng
        if STORE_WORDS.search(f):
            score += 4
        upper = sum(ch.isupper() for ch in s)
        if upper / max(letters, 1) > 0.7:
            score += 2
        if 4 <= len(s) <= 60:
            score += 1
        if score > best_score:
            best, best_score = s, score
    return best


# ====================================================================== Tổng tiền
P1 = re.compile(rf"({T}\s*({C}\s*)?thanh\s*toan|{T}\s*tien\s*thanh\s*toan|phai\s*thanh\s*toan|"
                rf"tien\s*phai\s*tra|khach\s*(phai\s*)?tra|grand\s*total|amount\s*due|{T}\s*tien\s*phai|"
                rf"sau\s*(khi\s*)?(g\w{{0,2}}m\s*gia|chiet\s*khau|khuyen\s*mai|\bck\b|\bkm\b))")
P2 = re.compile(rf"({T}\s*{C}|{T}\s*tien|{T}\s*so\s*tien|{T}\s*hoa\s*don|\btotal\b|{C}\s*thanh\s*tien|\b{T}\b)")
P3 = re.compile(rf"(thanh\s*tien|{C}\s*tien\s*hang|tam\s*tinh|subtotal|tien\s*hang)")
NOT_TOTAL = re.compile(r"(khach\s*dua|tien\s*thua|tien\s*thoi|tra\s*lai|tien\s*mat|\bcash\b|\bchange\b|tien\s*khach)")
VAT_ONLY = re.compile(r"(\bvat\b|\bthue\b)")


def _amount_on_line(lines, i):
    """Lấy số tiền cuối cùng của dòng i; nếu dòng không có số thì thử dòng kế tiếp."""
    found = MONEY_RE.findall(_normalize(lines[i]))
    if not found and i + 1 < len(lines):
        found = MONEY_RE.findall(_normalize(lines[i + 1]))
    return parse_money(found[-1]) if found else None


def find_total(lines):
    """Tìm tổng tiền thanh toán. Trả về (tổng, ghi_chú_cảnh_báo)."""
    folded = [fold(l) for l in lines]
    for pattern in (P1, P2, P3):
        hits = []
        for i, f in enumerate(folded):
            if not pattern.search(f) or NOT_TOTAL.search(f):
                continue
            if pattern is not P1 and VAT_ONLY.search(f) and not re.search(rf"{T}|total|thanh\s*toan", f):
                continue
            value = _amount_on_line(lines, i)
            if value:
                hits.append(value)
        if hits:
            return hits[-1], None  # lấy dòng tổng ở dưới cùng
    # Dự phòng: số tiền lớn nhất trên hóa đơn (bỏ qua dãy số giống số điện thoại)
    values = []
    for line, f in zip(lines, folded):
        if re.search(r"(sdt|\bdt\b|\btel\b|hotline|\bmst\b|ma\s*so)", f) or PHONE.search(line):
            continue
        for tok in MONEY_RE.findall(_normalize(line)):
            if not tok.startswith("0"):
                v = parse_money(tok)
                if v < 1_000_000_000:
                    values.append(v)
    if values:
        return max(values), "Không thấy dòng 'Tổng cộng', hệ thống tạm lấy số tiền lớn nhất — vui lòng kiểm tra lại."
    return None, None


# ====================================================================== Danh sách sản phẩm
NON_ITEM = re.compile(
    rf"(\b{T}\b|total|thanh\s*toan|tam\s*tinh|subtotal|\bvat\b|\bthue\b|chiet\s*khau|giam\s*gia|khuyen\s*mai|"
    rf"khach\s*dua|tien\s*thua|tien\s*mat|tra\s*lai|tien\s*thoi|cam\s*on|hotline|website|www\.|http|\bmst\b|"
    rf"ma\s*so\s*thue|dia\s*chi|d/c|\bdc\b|\bdt\b|sdt|\btel\b|dien\s*thoai|thu\s*ngan|nhan\s*vien|\bquay\b|"
    rf"so\s*hd|hoa\s*d[o0]\W?n|invoice|\bbill\b|receipt|\bngay\b|\bdate\b|\bgio\b|ma\s*hd|\bdiem\b|\bpoint\b|"
    rf"ten\s*hang|don\s*gia|thanh\s*tien|\bpos\b|{C}\s*tien|tien\s*hang)")

EXPIRY_RE = re.compile(r"(ngay\s*het\s*han|han\s*su\s*dung|han\s*dung|\bhsd\b|\bnsx\b|\bexp\b)")

HEADER_HINTS = [
    r"ten\s*hang|ten\s*sp|mat\s*hang|san\s*pham|dien\s*giai|hang\s*hoa|\bitem\b|description|\bten\b",
    r"\bsl\b|so\s*luong|\bqty\b|\bso\s*lg\b",
    r"don\s*gia|\bdg\b|d\.\s*gia|\bprice\b|\bgia\b",
    r"thanh\s*tien|t\.\s*tien|\bamount\b",
]
STRONG_TOTAL = re.compile(rf"(\b{T}\b|total|thanh\s*toan|tam\s*tinh|subtotal|{C}\s*tien\s*hang)")

ITEM_TAIL = re.compile(rf"^(?P<name>.*?)(?P<nums>(?:\s+(?:{NUM})){{1,4}})$")
ONLY_NUMS = re.compile(rf"^(?:{NUM})(?:\s+(?:{NUM})){{0,3}}$")


# Cột "Ghi chú" cuối bảng (vd "giá tăng") nằm sau thành tiền làm dòng không còn kết thúc bằng số
NOTE_TAIL = re.compile(r"^(?P<body>.*?\d{1,3}(?:[.,]\d{3})+)\s+(?P<note>(?:[^\W\d_]+\s*){1,3})$")


def _strip_note(s):
    m = NOTE_TAIL.match(s)
    return m.group("body") if m else s


def _is_plain_qty(tok, maxd=2):
    return bool(re.fullmatch(rf"\d{{1,{maxd}}}(?:[.,]\d{{1,2}})?", tok))


# Các từ thường gặp trong dòng tiêu đề cột (kể cả khi ô tiêu đề bị xuống dòng: "Đơn / giá")
HEADER_VOCAB = {"tt", "stt", "san", "pham", "ten", "hang", "hoa", "don", "gia", "sl", "so", "luong", "thanh",
                "tien", "dvt", "dg", "t.tien", "d.gia", "ma", "dien", "giai", "mat", "qty", "price",
                "amount", "item", "description", "t", "chiet", "khau", "ck"}


def _is_header_remnant(f):
    words = re.findall(r"[a-z0-9.]+", f)
    return bool(words) and all(w in HEADER_VOCAB for w in words)


def _column_order(header_text):
    """Đọc tiêu đề cột để biết thứ tự: 'qpa' = SL, Đơn giá, Thành tiền ; 'pqa' = Đơn giá, SL, Thành tiền."""
    pm = re.search(r"\bdon\b|don\s*gia|\bdg\b|d\.\s*gia|\bprice\b|\bgia\b", header_text)
    qm = re.search(r"\bsl\b|so\s*luong|\bqty\b|\bso\s*lg\b", header_text)
    if pm and qm:
        return "pqa" if pm.start() < qm.start() else "qpa"
    return None


def _interpret_numbers(tokens, order_hint=None):
    """Từ 1-3 số cuối dòng suy ra (số lượng, đơn giá, thành tiền, cần_kiểm_tra).
    Với 3 số, thử cả hai thứ tự cột (SL-Đơn giá-Thành tiền và Đơn giá-SL-Thành tiền)
    rồi chọn thứ tự thỏa SL × đơn giá = thành tiền."""
    n = len(tokens)
    try:
        if n == 4:
            # Hóa đơn có cột chiết khấu: Đơn giá, SL, Chiết khấu, Thành tiền (hoặc SL, Đơn giá, CK, Thành tiền)
            amount, discount = parse_money(tokens[3]), parse_money(tokens[2])
            for q, p in ((tokens[1], tokens[0]), (tokens[0], tokens[1])):
                if not _is_plain_qty(q, 3):
                    continue
                qty, price = parse_qty(q), parse_money(p)
                if abs(qty * price - discount - amount) <= 0.02 * amount + 1:
                    return qty, price, amount, False
            return _interpret_numbers([tokens[0], tokens[1], tokens[3]], order_hint)
        if n == 3:
            amount = parse_money(tokens[2])
            tried = []
            for order in ("qpa", "pqa"):
                q, p = (tokens[0], tokens[1]) if order == "qpa" else (tokens[1], tokens[0])
                if not _is_plain_qty(q, 3):   # "4,000" không thể là số lượng
                    continue
                qty, price = parse_qty(q), parse_money(p)
                tried.append((order, qty, price))
                if abs(qty * price - amount) <= 0.02 * amount + 1:
                    return qty, price, amount, False
            if tried:  # không thứ tự nào khớp: theo tiêu đề cột, tự suy đơn giá = thành tiền / SL
                _, qty, price = next((t for t in tried if t[0] == order_hint), tried[0])
                if qty:
                    price = round(amount / qty)
                return qty, price, amount, True
            qty, price = parse_qty(tokens[0]), parse_money(tokens[1])
            return qty, price, amount, True
        if n == 2:
            a, b = tokens
            amount = parse_money(b)
            if _is_plain_qty(a):  # "2 50.000" -> SL=2, thành tiền=50.000
                qty = parse_qty(a)
                price = round(amount / qty) if qty else amount
                return qty, price, amount, False
            price = parse_money(a)  # "25.000 50.000" -> đơn giá, thành tiền
            ratio = amount / price if price else 1
            qty = round(ratio) if abs(ratio - round(ratio)) < 0.01 and round(ratio) >= 1 else 1
            return qty, price, amount, qty * price != amount
        amount = parse_money(tokens[0])
        return 1, amount, amount, False
    except (ValueError, ZeroDivisionError):
        return None


def _strip_index(piece):
    """Bỏ số thứ tự (TT) ở đầu dòng: '1 CG97 - XANH' -> 'CG97 - XANH'."""
    return re.sub(r"^\d{1,2}\s*[.)\-:]?\s+(?=[^\W\d_])", "", piece.strip())


def _finalize_name(name):
    name = re.sub(r"\s+", " ", name).strip(" .,:;-_*")
    return name


def _make_item(name, res):
    qty, price, amount, review = res
    return {"name": _finalize_name(name), "_raw": name, "quantity": qty, "unit_price": price,
            "amount": amount, "needs_review": review}


def find_items(lines, ys=None):
    """Lấy danh sách sản phẩm nằm giữa dòng tiêu đề cột và dòng tổng tiền.

    ys (tuỳ chọn): toạ độ y của từng dòng. Khi có, hệ thống dùng nó để ghép các dòng tên bị xuống hàng
    trong cùng một ô của bảng (VD "RUỘT BÚT GEL -" / "CG97 - XANH - ... số liệu" / "(Cái)")."""
    folded = [fold(l) for l in lines]

    # 1) Xác định vùng chứa sản phẩm
    header_idx = None
    for i, f in enumerate(folded):
        if sum(bool(re.search(h, f)) for h in HEADER_HINTS) >= 2:
            header_idx = i
            break
    start = 0 if header_idx is None else header_idx + 1
    while start < len(lines) and header_idx is not None and _is_header_remnant(folded[start]):
        start += 1       # bỏ nốt phần tiêu đề bị xuống dòng ("giá tiền")
    order_hint = _column_order(" ".join(folded[header_idx:start])) if header_idx is not None else None
    end = len(lines)
    for i in range(start, len(lines)):
        if STRONG_TOTAL.search(folded[i]) and not re.search(r"ten\s*hang|don\s*gia", folded[i]):
            end = i
            break

    # 2) Phân loại từng dòng: item (tên + số) / cont (chỉ có số) / name (chỉ có tên) / index / skip
    kinds = {}
    for i in range(start, end):
        s, f = _strip_note(_normalize(lines[i])), folded[i]
        if EXPIRY_RE.search(f):
            kinds[i] = ("ignore",)       # "Ngày hết hạn: ..." xen giữa tên hàng và dòng số liệu: bỏ qua nhưng không ngắt tên hàng
        elif not s or NON_ITEM.search(f) or DATE_ANY.search(s) or PHONE.search(s) or _is_header_remnant(f):
            kinds[i] = ("skip",)
        elif ONLY_NUMS.match(s):
            toks = s.split()
            if len(toks) == 1 and re.fullmatch(r"\d{1,2}", toks[0]):
                kinds[i] = ("index",)                 # số thứ tự đứng riêng một dòng
            else:
                res = _interpret_numbers(toks, order_hint)
                kinds[i] = ("cont", res) if res and res[2] >= 500 else ("skip",)
        else:
            m = ITEM_TAIL.match(s)
            if m and _letters(m.group("name")) >= 2:
                toks = m.group("nums").split()
                res = _interpret_numbers(toks, order_hint)
                name_part = m.group("name")
                if len(toks) == 4 and (not res or res[3]):   # 4 số không khớp: số đầu là phần của tên (vd "200 trang")
                    res = _interpret_numbers(toks[1:], order_hint)
                    name_part = name_part + " " + toks[0]
                piece = _strip_index(name_part)
                kinds[i] = ("item", piece, res) if res and res[2] >= 500 and _letters(piece) >= 2 else ("skip",)
            elif _letters(s) >= 2:
                kinds[i] = ("name", _strip_index(s))
            else:
                kinds[i] = ("skip",)

    def next_anchor(i):
        for j in range(i + 1, end):
            if kinds[j][0] in ("item", "cont"):
                return j
        return None

    # 3) Ghép thành các sản phẩm
    items, pending = [], []
    last_anchor = None          # chỉ số dòng chứa số liệu của sản phẩm trước (nếu dòng đó có cả tên)
    for i in range(start, end):
        kind = kinds[i]
        if kind[0] == "ignore":
            continue
        if kind[0] == "skip":
            pending = []
        elif kind[0] == "name":
            if ys is not None and last_anchor is not None and not pending:
                # Dòng tên nằm gần dòng số liệu của sản phẩm trước hơn sản phẩm sau -> là phần đuôi tên
                # (VD "(Cái)"); ngược lại là phần đầu tên của sản phẩm kế tiếp.
                j = next_anchor(i)
                d_prev = ys[i] - ys[last_anchor]
                d_next = (ys[j] - ys[i]) if j is not None else float("inf")
                if d_prev <= d_next * 0.9:
                    items[-1]["_raw"] += " " + kind[1]       # giữ nguyên dấu "-" giữa các mảnh tên
                    items[-1]["name"] = _finalize_name(items[-1]["_raw"])
                    continue
            pending.append(kind[1])
        elif kind[0] == "cont":
            if pending:
                items.append(_make_item(" ".join(pending), kind[1]))
            pending, last_anchor = [], None
        elif kind[0] == "item":
            # Ghép các dòng tên đứng trước chỉ khi đang ở trong bảng (đã thấy dòng tiêu đề cột)
            prefix = pending if header_idx is not None else []
            items.append(_make_item(" ".join(prefix + [kind[1]]), kind[2]))
            pending, last_anchor = [], i
    for it in items:
        it.pop("_raw", None)
    return items


# ====================================================================== Hàm chính
def extract_from_lines(lines, confidence=None, ys=None):
    """Trích xuất toàn bộ trường thông tin từ danh sách dòng văn bản (ys: toạ độ y từng dòng, tuỳ chọn)."""
    pairs = [(l.strip(), ys[i] if ys is not None else None) for i, l in enumerate(lines) if l and l.strip()]
    lines = [p[0] for p in pairs]
    ys = [p[1] for p in pairs] if ys is not None else None
    warnings = []

    store = find_store_name(lines)
    invoice_date = find_date(lines)
    items = find_items(lines, ys)
    total, total_warning = find_total(lines)
    if total_warning:
        warnings.append(total_warning)

    items_sum = sum(it["amount"] for it in items)
    if total is None and items:
        total = items_sum
        warnings.append("Không tìm thấy tổng tiền, hệ thống tạm cộng từ các dòng sản phẩm.")
    elif total is not None and items and abs(total - items_sum) > max(1, 0.01 * total):
        warnings.append(
            f"Tổng các dòng sản phẩm ({items_sum:,.0f}) khác tổng tiền trên hóa đơn ({total:,.0f}) "
            "— có thể do giảm giá/VAT hoặc OCR đọc thiếu dòng.".replace(",", "."))
    if not store:
        warnings.append("Chưa xác định được tên cửa hàng.")
    if not invoice_date:
        warnings.append("Chưa xác định được ngày lập hóa đơn.")
    if not items:
        warnings.append("Chưa nhận dạng được sản phẩm nào — hãy thử ảnh rõ nét hơn hoặc nhập tay.")
    if any(it["needs_review"] for it in items):
        warnings.append("Một số dòng sản phẩm có số liệu chưa khớp (SL × đơn giá ≠ thành tiền), được tô màu để bạn kiểm tra.")

    return {
        "store_name": store,
        "invoice_date": invoice_date,
        "items": items,
        "total": total or 0,
        "confidence": confidence,
        "raw_text": "\n".join(lines),
        "warnings": warnings,
    }


def extract_invoice(ocr_items):
    """Nhận list[OcrItem] từ ocr_engine, trả về dict thông tin hóa đơn."""
    lines, ys = group_lines_y(ocr_items)
    scores = [it.score for it in ocr_items if it.text.strip()]
    confidence = round(sum(scores) / len(scores), 4) if scores else 0.0
    return extract_from_lines(lines, confidence, ys)