# -*- coding: utf-8 -*-
"""Module OCR: đọc ảnh, tiền xử lý và nhận dạng văn bản bằng PaddleOCR.

Kết quả trả về là danh sách OcrItem (văn bản + độ tin cậy + toạ độ 4 góc),
module extractor.py sẽ dùng danh sách này để lấy ra các trường thông tin.
"""
import os
import threading
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

import config


@dataclass
class OcrItem:
    text: str
    score: float
    box: list  # [[x1,y1],[x2,y2],[x3,y3],[x4,y4]]


# ---------------------------------------------------------------- Ảnh
def load_image(path):
    """Đọc ảnh (hỗ trợ đường dẫn có dấu tiếng Việt trên Windows). Trả về None nếu không phải ảnh."""
    try:
        data = np.fromfile(str(path), dtype=np.uint8)
        return cv2.imdecode(data, cv2.IMREAD_COLOR)
    except Exception:
        return None


def preprocess(img):
    """Tiền xử lý nhẹ: thu nhỏ ảnh quá lớn, phóng to ảnh quá nhỏ."""
    h, w = img.shape[:2]
    longest, shortest = max(h, w), min(h, w)
    if longest > config.MAX_IMAGE_SIDE:
        scale = config.MAX_IMAGE_SIDE / longest
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    elif shortest < config.MIN_IMAGE_SIDE:
        scale = min(config.MIN_IMAGE_SIDE / shortest, 3.0)
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    return img


# ---------------------------------------------------------------- PaddleOCR
class PaddleEngine:
    def __init__(self):
        import paddleocr
        from paddleocr import PaddleOCR

        self.major = int(str(getattr(paddleocr, "__version__", "3")).split(".")[0])
        last_err = None
        # Thử lần lượt: tiếng Việt -> hệ chữ Latin -> tiếng Anh
        for lang in dict.fromkeys([config.OCR_LANG, "latin", "en"]):
            try:
                if self.major >= 3:
                    self.ocr = PaddleOCR(
                        lang=lang,
                        enable_mkldnn=False,
                        use_doc_orientation_classify=True,
                        use_doc_unwarping=False,
                        use_textline_orientation=False,
                    )
                else:  # PaddleOCR 2.x
                    self.ocr = PaddleOCR(lang=lang, use_angle_cls=True, show_log=False)
                self.lang = lang
                print(f"[OCR] PaddleOCR {self.major}.x đã sẵn sàng (lang={lang})")
                return
            except Exception as e:  # noqa: BLE001
                last_err = e
                print(f"[OCR] Không khởi tạo được lang={lang}: {e}")
        raise RuntimeError(f"Không khởi tạo được PaddleOCR: {last_err}")

    @staticmethod
    def _oriented_image(data, img):
        """Ảnh sau khi PaddleOCR tự xoay đúng chiều (toạ độ các ô chữ nằm trên ảnh này).
        Trả về None nếu không lấy được (khi đó bước đọc lại dòng ngày sẽ bị bỏ qua, không ảnh hưởng kết quả chính)."""
        try:
            dpr = data.get("doc_preprocessor_res")
            if dpr is None:
                return img
            out = dpr.get("output_img")
            if out is None:
                out = dpr.get("rot_img")
            return np.asarray(out) if out is not None else None
        except Exception:  # noqa: BLE001
            return None

    def recognize_crop(self, img):
        """OCR một mảnh ảnh nhỏ (không tự xoay lại ảnh). Dùng để đọc lại dòng ngày."""
        if self.major < 3:
            return []
        try:
            results = self.ocr.predict(img, use_doc_orientation_classify=False, use_doc_unwarping=False)
        except Exception:  # noqa: BLE001  (bản PaddleOCR không nhận tham số này)
            results = self.ocr.predict(img)
        items = []
        for res in results:
            data = res if isinstance(res, dict) else res.json.get("res", {})
            texts = data.get("rec_texts") or []
            scores = data.get("rec_scores")
            polys = data.get("rec_polys")
            if polys is None:
                polys = data.get("dt_polys")
            if scores is None:
                scores = [1.0] * len(texts)
            for i, text in enumerate(texts):
                box = np.asarray(polys[i]).tolist() if polys is not None else [[0, i * 20]] * 4
                items.append(OcrItem(str(text), float(scores[i]), box))
        return items

    def recognize(self, img):
        items = []
        self.last_img = img   # ảnh mà toạ độ các ô chữ tương ứng (bước đọc lại dòng ngày cần)
        if self.major >= 3:
            for res in self.ocr.predict(img):
                data = res if isinstance(res, dict) else res.json.get("res", {})
                self.last_img = self._oriented_image(data, img)
                texts = data.get("rec_texts") or []
                scores = data.get("rec_scores")
                polys = data.get("rec_polys")
                if polys is None:
                    polys = data.get("dt_polys")
                if scores is None:
                    scores = [1.0] * len(texts)
                for i, text in enumerate(texts):
                    box = np.asarray(polys[i]).tolist() if polys is not None else [[0, i * 20]] * 4
                    items.append(OcrItem(str(text), float(scores[i]), box))
        else:
            result = self.ocr.ocr(img, cls=True)
            for line in (result[0] if result else []) or []:
                box, (text, score) = line
                items.append(OcrItem(str(text), float(score), np.asarray(box).tolist()))
        return items


# ---------------------------------------------------------------- Tesseract (dự phòng)
class TesseractEngine:
    """Engine dự phòng, dùng khi chưa cài được PaddleOCR (OCR_ENGINE=tesseract)."""

    def __init__(self):
        import pytesseract

        self.pt = pytesseract
        try:
            langs = pytesseract.get_languages()
        except Exception:
            langs = ["eng"]
        self.lang = "vie+eng" if "vie" in langs else "eng"
        print(f"[OCR] Tesseract đã sẵn sàng (lang={self.lang})")

    def recognize(self, img):
        d = self.pt.image_to_data(img, lang=self.lang, config="--psm 6",
                                  output_type=self.pt.Output.DICT)
        lines = {}
        for i, text in enumerate(d["text"]):
            text = text.strip()
            if not text:
                continue
            key = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
            x, y, w, h = d["left"][i], d["top"][i], d["width"][i], d["height"][i]
            conf = float(d["conf"][i]) if str(d["conf"][i]) != "-1" else 0.0
            lines.setdefault(key, []).append((x, y, w, h, text, conf))
        items = []
        for words in lines.values():
            words.sort(key=lambda t: t[0])
            x1 = min(w[0] for w in words)
            y1 = min(w[1] for w in words)
            x2 = max(w[0] + w[2] for w in words)
            y2 = max(w[1] + w[3] for w in words)
            text = " ".join(w[4] for w in words)
            conf = sum(w[5] for w in words) / len(words) / 100.0
            items.append(OcrItem(text, conf, [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]))
        return items


# ---------------------------------------------------------------- Đọc lại dòng ngày
def _date_crop_variants(crop):
    """Tạo vài phiên bản của mảnh ảnh dòng ngày để thử đọc lại.
    Chữ số in mờ thường lộ ra sau khi phóng to và tăng tương phản."""
    h, w = crop.shape[:2]
    scale = float(np.clip(1400.0 / max(w, 1), 1.5, 3.0))
    big = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    gray = cv2.cvtColor(big, cv2.COLOR_BGR2GRAY) if big.ndim == 3 else big

    def to_bgr(g):
        return cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)

    out = [to_bgr(gray)]                                                   # 1) chỉ phóng to
    clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))
    out.append(to_bgr(clahe.apply(gray)))                                  # 2) tăng tương phản cục bộ
    bg = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25)))
    norm = cv2.divide(gray, bg, scale=255)                                 # bỏ nền/bóng đổ
    lut = np.array([255.0 * (i / 255.0) ** 3 for i in range(256)], dtype=np.uint8)
    out.append(to_bgr(cv2.LUT(norm, lut)))                                 # 3) làm đậm nét mờ
    thr = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 12)
    out.append(to_bgr(thr))                                                # 4) nhị phân hóa thích nghi
    # 5) xóa các chấm dẫn "......" (mảnh nhỏ) để chỉ còn chữ/số, vì dãy chấm dài dễ làm bộ nhận dạng bỏ sót số nhạt
    dark = cv2.LUT(norm, lut)
    ink = (dark < 200).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    small = 0.12 * gray.shape[0]
    clean = np.full(gray.shape, 255, np.uint8)
    for i in range(1, n):
        w_i, h_i = stats[i, cv2.CC_STAT_WIDTH], stats[i, cv2.CC_STAT_HEIGHT]
        if w_i < small and h_i < small:
            continue                                                       # chấm/nhiễu nhỏ -> bỏ
        clean[labels == i] = 0
    out.append(to_bgr(clean))
    return out, scale


def refine_date_line(engine, items):
    """Nếu hóa đơn có dòng "ngày ... tháng ... năm ..." nhưng OCR đọc thiếu số nên không ra ngày hợp lệ,
    cắt riêng dòng đó, phóng to/tăng tương phản rồi OCR lại. Chỉ thay dòng cũ khi đọc lại ra được ngày hợp lệ,
    còn không thì giữ nguyên kết quả ban đầu. Chỉ chạy khi OCR lần đầu chưa tìm được ngày nên không làm chậm các ảnh bình thường."""
    if not getattr(config, "OCR_RETRY_DATE", True):
        return items
    img = getattr(engine, "last_img", None)
    if img is None or not hasattr(engine, "recognize_crop"):
        return items

    import extractor  # import muộn để tránh phụ thuộc vòng khi nạp module

    if any(extractor.find_date([it.text]) for it in items):
        return items                                   # đã có ngày hợp lệ
    import re

    def looks_like_date_line(text):
        f = extractor.fold(text)
        if "thang" in f:
            return True
        # OCR có thể đọc sai chữ "tháng" (vd "háng", "tháa") nhưng vẫn còn "ngày 03 ..." kèm dãy chấm dẫn
        return bool(re.search(r"ng[a-z]y[\W_]*\d", f) and re.search(r"\.{3,}", text))

    cands = [it for it in items if looks_like_date_line(it.text)]
    if not cands:
        return items                                   # không có dòng kiểu "ngày ... tháng ... năm ..." để đọc lại
    target = next((it for it in cands if "ngay" in extractor.fold(it.text)), cands[0])

    xs = [p[0] for p in target.box]
    ys = [p[1] for p in target.box]
    H, W = img.shape[:2]
    line_h = max(ys) - min(ys)
    pad_x = max(60, int(0.1 * (max(xs) - min(xs))))
    pad_y = max(10, int(0.5 * line_h))
    x0, x1 = max(0, int(min(xs)) - pad_x), min(W, int(max(xs)) + pad_x)
    y0, y1 = max(0, int(min(ys)) - pad_y), min(H, int(max(ys)) + pad_y)
    if x1 - x0 < 20 or y1 - y0 < 10:
        return items
    crop = img[y0:y1, x0:x1]
    target_cy = (min(ys) + max(ys)) / 2.0

    variants, scale = _date_crop_variants(crop)
    debug = bool(os.environ.get("OCR_DEBUG_DATE"))
    for k, var in enumerate(variants, 1):
        new = engine.recognize_crop(var)
        if debug:   # đặt biến môi trường OCR_DEBUG_DATE=1 để lưu ảnh và in ra những gì từng cách đọc được
            dbg_dir = Path(__file__).resolve().parent / "evaluation"
            dbg_dir.mkdir(exist_ok=True)
            cv2.imencode(".png", var)[1].tofile(str(dbg_dir / f"date_debug_{k}.png"))
            print(f"[OCR-debug] cách {k}: " + " | ".join(f"{it.text!r} ({it.score:.2f})" for it in new))
        keep = []
        for it in new:   # chỉ giữ chữ nằm đúng dòng ngày, bỏ các dòng lân cận lọt vào mảnh cắt
            cy = y0 + (sum(p[1] for p in it.box) / len(it.box)) / scale
            if abs(cy - target_cy) <= 0.75 * max(line_h, 10):
                keep.append(it)
        keep.sort(key=lambda it: min(p[0] for p in it.box))
        text = " ".join(it.text for it in keep)
        if keep and extractor.find_date([text]):
            score = sum(it.score for it in keep) / len(keep)
            print(f"[OCR] đọc lại dòng ngày (cách {k}): '{target.text}' -> '{text}'")
            return [OcrItem(text, score, target.box) if it is target else it for it in items]
    print(f"[OCR] đã thử đọc lại dòng ngày nhưng vẫn chưa ra ngày hợp lệ: '{target.text}'")
    return items


# ---------------------------------------------------------------- API chính
_engine = None
_engine_lock = threading.Lock()   # tránh khởi tạo trùng
_run_lock = threading.Lock()      # PaddleOCR không nên chạy song song nhiều luồng


def get_engine():
    global _engine
    with _engine_lock:
        if _engine is None:
            _engine = TesseractEngine() if config.OCR_ENGINE == "tesseract" else PaddleEngine()
        return _engine


def run_ocr(image_path):
    """Đọc ảnh từ đường dẫn và trả về list[OcrItem]. Ném ValueError nếu file không phải ảnh."""
    img = load_image(image_path)
    if img is None:
        raise ValueError("File tải lên không phải là ảnh hợp lệ.")
    img = preprocess(img)
    engine = get_engine()
    with _run_lock:
        items = engine.recognize(img)
        try:
            items = refine_date_line(engine, items)
        except Exception as e:  # noqa: BLE001  (lỗi ở bước phụ không được làm hỏng kết quả chính)
            print(f"[OCR] bỏ qua bước đọc lại dòng ngày: {e}")
        return items
