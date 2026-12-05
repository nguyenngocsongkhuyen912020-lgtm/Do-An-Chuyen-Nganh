# 🧾 Hệ thống AI trích xuất hóa đơn bán lẻ bằng công nghệ OCR

Đồ án chuyên ngành – Khoa Toán Tin, Trường ĐH Sư phạm – ĐH Đà Nẵng.

Ứng dụng web cho phép **tải ảnh hóa đơn → nhận dạng bằng PaddleOCR → tự động lấy ra tên cửa hàng, ngày lập,
danh sách sản phẩm (số lượng, đơn giá, thành tiền), tổng tiền → kiểm tra/chỉnh sửa → lưu vào cơ sở dữ liệu**,
xem lịch sử, tìm kiếm, thống kê và xuất Excel.

## 1. Công nghệ sử dụng

| Thành phần | Công nghệ |
|---|---|
| OCR | **PaddleOCR** (mô hình PP-OCR, ngôn ngữ tiếng Việt) |
| Xử lý ảnh | OpenCV (đổi kích thước ảnh) |
| Backend | Python + **Flask** (REST API) |
| Trích xuất trường thông tin | Luật + biểu thức chính quy (`extractor.py`) |
| Cơ sở dữ liệu | **SQLite** (không cần cài thêm server) |
| Frontend | HTML + CSS + JavaScript thuần |
| Xuất báo cáo | openpyxl (file Excel .xlsx) |

## 2. Cài đặt & chạy

**Yêu cầu:** Python **3.10 – 3.12** (64-bit) và kết nối Internet ở lần chạy đầu (để tải mô hình OCR, vài chục MB).
> PaddlePaddle chưa hỗ trợ Python 3.13 trở lên – nếu máy bạn dùng 3.13, hãy cài thêm Python 3.11.

**Cách nhanh nhất**
- Windows: bấm đúp **`run.bat`**
- macOS / Linux: `./run.sh`

**Hoặc chạy thủ công**
```bash
python -m venv venv
venv\Scripts\activate          # Windows   (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
python app.py
```
Sau đó mở trình duyệt: **http://127.0.0.1:5000**

> Lần nhận dạng đầu tiên chậm (tải & nạp mô hình). Các lần sau chỉ khoảng 1–5 giây/ảnh.

## 3. Hướng dẫn sử dụng

1. Tab **Trích xuất hóa đơn**: kéo thả (hoặc chọn) ảnh hóa đơn → hệ thống tự nhận dạng.
2. Kiểm tra kết quả bên phải. Dòng **tô vàng** = số liệu chưa khớp (SL × đơn giá ≠ thành tiền). Có thể sửa trực tiếp,
   thêm/xóa dòng. Khi sửa SL hoặc đơn giá, thành tiền tự tính lại.
3. Bấm **Lưu hóa đơn**.
4. Tab **Lịch sử hóa đơn**: xem thống kê, tìm kiếm (theo cửa hàng / tên sản phẩm), lọc theo ngày, **Xem/Sửa**, **Xóa**,
   **Xuất Excel**.

Mẹo chụp ảnh để OCR chính xác: chụp thẳng, đủ sáng, không bị nhăn/mờ, hóa đơn chiếm phần lớn khung hình.

## 4. Cấu trúc thư mục

```
hoadon-ocr/
├── app.py              # Backend Flask: các API + phục vụ giao diện
├── ocr_engine.py       # Đọc ảnh, tiền xử lý, gọi PaddleOCR
├── extractor.py        # Trích xuất các trường thông tin từ kết quả OCR  (phần "AI" chính)
├── database.py         # Truy cập SQLite (bảng invoices, invoice_items)
├── config.py           # Cấu hình (cổng, ngôn ngữ OCR, giới hạn ảnh...)
├── templates/index.html, static/style.css, static/app.js    # Giao diện
├── tools/make_samples.py   # Tạo ảnh hóa đơn mẫu
├── tools/evaluate.py       # Đánh giá độ chính xác -> evaluation/report.csv
├── evaluation/ground_truth.json   # Đáp án đúng để đánh giá
├── sample_invoices/    # 4 ảnh hóa đơn mẫu để demo
└── tests/              # Kiểm thử tự động (extractor + API)
```

## 5. Quy trình xử lý (dùng cho chương Thiết kế hệ thống trong báo cáo)

```
Ảnh hóa đơn ──► Tiền xử lý (OpenCV) ──► PaddleOCR (phát hiện + nhận dạng chữ)
   ──► Gom các ô chữ thành từng dòng theo toạ độ ──► Trích xuất trường (extractor.py)
   ──► Người dùng kiểm tra/sửa ──► Lưu SQLite ──► Lịch sử / Thống kê / Xuất Excel
```

**Cách `extractor.py` tìm từng trường**

| Trường | Phương pháp |
|---|---|
| Tên cửa hàng | Chấm điểm các dòng đầu: loại dòng địa chỉ/SĐT/ngày; ưu tiên dòng có từ khóa cửa hàng, chữ in hoa, nằm gần đầu |
| Ngày lập | Regex: `dd/mm/yyyy`, `dd-mm-yy`, `yyyy-mm-dd`, "ngày .. tháng .. năm .."; kiểm tra ngày hợp lệ |
| Sản phẩm | Xác định vùng giữa dòng tiêu đề cột và dòng tổng; mỗi dòng tách `tên + (SL, đơn giá, thành tiền)`; hỗ trợ cả kiểu 2 dòng (tên một dòng, "2 x 25.000 50.000" dòng dưới) |
| Tổng tiền | Tìm theo mức ưu tiên: "Tổng thanh toán" > "Tổng cộng" > "Thành tiền"; bỏ qua "Tiền khách đưa/Tiền thừa"; dự phòng = số lớn nhất |
| Kiểm tra chéo | SL × đơn giá = thành tiền? Tổng các dòng = tổng tiền? → cảnh báo cho người dùng |

Điểm đáng chú ý: từ khóa được so khớp trên văn bản **đã bỏ dấu** nên OCR đọc sai/mất dấu tiếng Việt
(ví dụ "Téng cong") vẫn nhận ra được dòng tổng tiền.

## 6. Các API (cho phần Thiết kế backend)

| Method | Đường dẫn | Chức năng |
|---|---|---|
| POST | `/api/extract` | Tải ảnh (form-data `image`), trả JSON kết quả trích xuất (chưa lưu) |
| POST | `/api/invoices` | Lưu hóa đơn |
| GET | `/api/invoices?q=&from=&to=` | Danh sách + thống kê (có tìm kiếm/lọc) |
| GET / PUT / DELETE | `/api/invoices/<id>` | Xem / sửa / xóa |
| GET | `/api/export.xlsx` | Xuất Excel (2 sheet: Hóa đơn, Chi tiết sản phẩm) |

**Cơ sở dữ liệu:** `invoices(id, store_name, invoice_date, total, image_file, raw_text, confidence, created_at, updated_at)`
1 — N `invoice_items(id, invoice_id, name, quantity, unit_price, amount)`.

## 7. Kiểm thử & đánh giá (cho chương "Kiểm thử và đánh giá")

**Kiểm thử tự động** (16 ca kiểm thử: logic trích xuất + API): `python -m pytest tests -q` (cần `pip install pytest`).

**Đánh giá độ chính xác trên tập hóa đơn của bạn:**
1. Chụp/thu thập **30–50 hóa đơn thật** (siêu thị, quán cà phê, cửa hàng tiện lợi...), bỏ vào một thư mục, ví dụ `hoadon_that/`.
2. Với mỗi ảnh, gõ đáp án đúng vào file JSON theo mẫu `evaluation/ground_truth.json`.
3. Chạy: `python tools/evaluate.py --images hoadon_that --truth evaluation/ground_truth_cua_toi.json`
4. Lấy các số liệu (tỉ lệ đúng tên cửa hàng / ngày / tổng tiền, recall – precision của sản phẩm, thời gian xử lý)
   để đưa vào báo cáo. Hãy phân tích các trường hợp sai (ảnh mờ, hóa đơn nhăn, font nhiệt mờ...) và nêu hướng cải thiện.

> ⚠ 4 ảnh trong `sample_invoices/` là ảnh **tổng hợp, sạch**, chỉ để demo — độ chính xác trên chúng
> **không đại diện** cho hóa đơn thật. Số liệu trong báo cáo phải lấy từ hóa đơn thật.

## 8. Xử lý sự cố thường gặp

| Vấn đề | Cách xử lý |
|---|---|
| `pip install paddlepaddle` lỗi | Kiểm tra Python 3.10–3.12, 64-bit. Thử `python -m pip install --upgrade pip` rồi cài lại |
| Lần đầu chạy rất lâu / báo lỗi tải mô hình | Cần Internet để tải mô hình lần đầu; chờ 1–2 phút |
| Báo lỗi `lang` | Đặt biến môi trường `OCR_LANG=latin` (hệ thống cũng tự thử `latin` → `en`) |
| Kết quả sai nhiều | Chụp lại ảnh rõ/thẳng/đủ sáng; sửa tay trên giao diện rồi lưu |
| Cổng 5000 bị chiếm | Đặt `PORT=5001` (Windows: `set PORT=5001` rồi `python app.py`) |
| Không cài được PaddleOCR | Tạm dùng Tesseract: cài Tesseract + `pip install pytesseract`, đặt `OCR_ENGINE=tesseract` |

## 9. Hướng phát triển

- Học máy cho phần trích xuất trường (LayoutLM/Donut) thay cho luật; tự căn thẳng & khử nhiễu ảnh chụp nghiêng.
- Đăng nhập nhiều người dùng, phân loại chi tiêu theo nhóm hàng, biểu đồ thống kê theo tháng.
- Đóng gói bằng Docker.
