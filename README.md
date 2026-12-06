# BillMeow: trích xuất hóa đơn bán lẻ bằng OCR

Đồ án chuyên ngành, Khoa Toán Tin, Trường ĐH Sư phạm, ĐH Đà Nẵng.

BillMeow là ứng dụng web đọc ảnh hóa đơn bán lẻ tiếng Việt. Người dùng tải ảnh lên, hệ thống nhận dạng chữ bằng PaddleOCR rồi tự lấy ra tên cửa hàng, ngày lập, danh sách sản phẩm (số lượng, đơn giá, thành tiền) và tổng tiền. Người dùng kiểm tra, sửa chỗ nào đọc sai, lưu vào cơ sở dữ liệu, sau đó xem lại, tìm kiếm, thống kê và xuất ra Excel.

Mục tiêu là bỏ bớt việc gõ lại hóa đơn bằng tay ở các cửa hàng nhỏ. Hệ thống không thay hoàn toàn người nhập: OCR chưa đạt 100% nên bước kiểm tra và sửa vẫn cần thiết (xem mục [Kết quả đánh giá](#kết-quả-đánh-giá) và [Hạn chế đã biết](#hạn-chế-đã-biết)).

## Ảnh minh họa

| Trích xuất hóa đơn | Lịch sử hóa đơn |
|---|---|
| ![Trang trích xuất](docs/images/extract.png) | ![Trang lịch sử](docs/images/history.png) |

Ảnh đăng nhập và đăng ký nằm ở `docs/images/login.png` và `docs/images/register.png`.

## Tính năng

Đăng ký, đăng nhập và đăng xuất. Mỗi người dùng chỉ thấy hóa đơn của mình.

Tải ảnh bằng cách kéo thả hoặc chọn tệp (JPG, PNG, WEBP, tối đa 10 MB). Hệ thống trả về tên cửa hàng, ngày lập, danh sách sản phẩm và tổng tiền, kèm độ tin cậy của OCR và văn bản OCR gốc để đối chiếu.

Mọi trường đều sửa được trước khi lưu, có thể thêm hoặc xóa dòng sản phẩm. Khi sửa số lượng hoặc đơn giá, thành tiền tự tính lại. Dòng nào có số lượng nhân đơn giá khác thành tiền được tô vàng để người dùng chú ý.

Hóa đơn đã lưu có thể xem lại, sửa, xóa, tìm theo tên cửa hàng hoặc tên sản phẩm, lọc theo khoảng ngày, xem thống kê (số hóa đơn, tổng chi tiêu, trung bình mỗi hóa đơn) và xuất ra Excel.

## Công nghệ

| Thành phần | Công nghệ |
|---|---|
| OCR | PaddleOCR 3.7.0 trên PaddlePaddle 3.3.1, mô hình nhận dạng PP-OCRv6_medium_rec, ngôn ngữ tiếng Việt (mô hình có sẵn, không huấn luyện lại) |
| Xử lý ảnh | OpenCV (đổi kích thước, bù góc nghiêng) |
| Trích xuất trường thông tin | Luật và biểu thức chính quy, trong `extractor.py` |
| Backend | Python, Flask |
| Cơ sở dữ liệu | SQLite, không cần cài máy chủ riêng |
| Frontend | HTML, CSS, JavaScript thuần |
| Xuất báo cáo | openpyxl (.xlsx) |
| Kiểm thử | pytest |

## Bắt đầu

### Yêu cầu

Python 3.13 trên Windows. Đây là môi trường đã chạy và kiểm thử với các phiên bản thư viện ở trên. Các phiên bản Python khác chưa được kiểm tra lại sau khi nâng PaddleOCR lên 3.7.0.

Cần Internet ở lần chạy đầu để PaddleOCR tải mô hình, kích thước vài chục MB.

### Cài đặt và chạy

Cách nhanh nhất trên Windows là bấm đúp `run.bat` (macOS hoặc Linux: `./run.sh`).

Hoặc chạy thủ công trong PowerShell:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Trên macOS hoặc Linux, thay lệnh kích hoạt bằng `source venv/bin/activate`.

Khi chạy, cửa sổ lệnh in dòng "Mở trình duyệt tại" kèm địa chỉ, mặc định là http://127.0.0.1:5000. Mở địa chỉ đó trên trình duyệt, đăng ký một tài khoản rồi đăng nhập.

Lần nhận dạng đầu tiên chậm vì phải tải và nạp mô hình, có thể mất 1 đến 2 phút. Sau đó mỗi ảnh mất khoảng 40 đến 80 giây trên CPU (đo trên laptop Lenovo LOQ, không dùng GPU). Thời gian này gần như toàn bộ nằm ở bước OCR.

### Biến môi trường và cấu hình

Các tham số chính nằm trong `config.py`. Một số tham số đọc từ biến môi trường:

| Biến | Tác dụng |
|---|---|
| `PORT` | Đổi cổng chạy web nếu cổng 5000 đã bị chiếm |
| `SECRET_KEY` | Khóa ký cookie đăng nhập. Nếu không đặt, hệ thống tự sinh một lần và lưu ở `data/secret_key.txt` |
| `OCR_LANG` | Ngôn ngữ OCR. Đặt `latin` nếu báo lỗi ngôn ngữ |
| `OCR_RETRY_DATE` | Bật hoặc tắt bước đọc lại riêng dòng ngày |
| `OCR_DEBUG_DATE` | Đặt `1` để in thông tin gỡ lỗi của bước đọc lại dòng ngày |

## Hướng dẫn sử dụng

1. Đăng ký tài khoản (tên đăng nhập 3 đến 30 ký tự gồm chữ không dấu, số, dấu gạch dưới hoặc dấu chấm; mật khẩu từ 6 ký tự) rồi đăng nhập.
2. Ở tab Trích xuất hóa đơn, kéo thả hoặc chọn ảnh hóa đơn. Hệ thống tự nhận dạng.
3. Xem kết quả ở cột bên phải, sửa chỗ nào đọc sai, thêm hoặc xóa dòng sản phẩm. Mở "Xem văn bản OCR gốc" nếu cần đối chiếu.
4. Bấm Lưu hóa đơn.
5. Sang tab Lịch sử hóa đơn để xem thống kê, tìm kiếm, lọc theo ngày, xem hoặc sửa, xóa hóa đơn, và xuất Excel.

Để OCR chính xác hơn, chụp thẳng, đủ sáng, giấy không nhăn hoặc mờ, và để hóa đơn chiếm phần lớn khung hình.

## Cách hoạt động

```
Ảnh hóa đơn
  -> Tiền xử lý (OpenCV)
  -> PaddleOCR (phát hiện và nhận dạng chữ)
  -> Gom các ô chữ thành từng hàng theo tọa độ
  -> Trích xuất trường (extractor.py)
  -> Người dùng kiểm tra, sửa
  -> Lưu SQLite
  -> Lịch sử, thống kê, xuất Excel
```

`extractor.py` tìm từng trường như sau:

| Trường | Phương pháp |
|---|---|
| Tên cửa hàng | Chấm điểm các dòng ở phần đầu và phần cuối hóa đơn: loại dòng địa chỉ, số điện thoại, ngày; ưu tiên dòng có từ khóa cửa hàng, chữ in hoa. Để trống nếu hóa đơn không in tên |
| Ngày lập | Biểu thức chính quy cho các dạng `dd/mm/yyyy`, `dd-mm-yy`, `yyyy-mm-dd`, "ngày .. tháng .. năm ..", rồi kiểm tra ngày hợp lệ. Nếu dòng ngày thiếu số (thường do chấm dẫn), cắt riêng dòng đó, làm sạch rồi cho OCR chạy lần hai |
| Sản phẩm | Lấy vùng giữa dòng tiêu đề cột và dòng tổng. Mỗi hàng tách thành tên, số lượng, đơn giá, thành tiền. Hỗ trợ cả kiểu hai dòng (tên một dòng, "2 x 25.000 50.000" ở dòng dưới) |
| Tổng tiền | Ưu tiên theo thứ tự: dòng "sau giảm giá" nếu có, "Tổng thanh toán", "Tổng cộng", "Thành tiền". Bỏ qua "Tiền khách đưa" và "Tiền thừa". Nếu không tìm thấy thì lấy số lớn nhất |
| Kiểm tra chéo | Số lượng nhân đơn giá có bằng thành tiền không, tổng các dòng có bằng tổng tiền không. Nếu lệch thì cảnh báo người dùng |

Từ khóa được so khớp trên văn bản đã bỏ dấu, nên khi OCR đọc mất dấu tiếng Việt (ví dụ "Téng cong") hệ thống vẫn nhận ra dòng tổng tiền.

## API

| Phương thức | Đường dẫn | Chức năng |
|---|---|---|
| GET, POST | `/register`, `/login`, `/logout` | Đăng ký, đăng nhập, đăng xuất |
| POST | `/api/extract` | Nhận ảnh (form-data `image`), trả JSON kết quả trích xuất kèm thời gian xử lý, chưa lưu |
| GET | `/api/invoices?q=&from=&to=` | Danh sách hóa đơn của người dùng kèm thống kê, có tìm kiếm và lọc ngày |
| POST | `/api/invoices` | Lưu hóa đơn mới |
| GET, PUT, DELETE | `/api/invoices/<id>` | Xem, sửa, xóa một hóa đơn |
| GET | `/api/export.xlsx` | Xuất Excel hai trang tính: Hóa đơn, Chi tiết sản phẩm |

Mọi đường dẫn `/api` yêu cầu đăng nhập, nếu chưa đăng nhập sẽ trả mã 401.

## Cơ sở dữ liệu

SQLite với ba bảng:

```
users(id, username, password_hash, created_at)
  1 - n invoices(id, user_id, store_name, invoice_date, total, image_file, raw_text, confidence, created_at, updated_at)
          1 - n invoice_items(id, invoice_id, name, quantity, unit_price, amount)
```

Xóa một hóa đơn sẽ xóa theo các dòng sản phẩm của nó. Mật khẩu chỉ lưu dạng đã băm.

## Cấu trúc thư mục

```
hoadon-ocr/
├── app.py                    # Backend Flask: trang web, đăng nhập, các API, xuất Excel
├── ocr_engine.py             # Đọc ảnh, tiền xử lý, gọi PaddleOCR, đọc lại dòng ngày
├── extractor.py              # Trích xuất các trường từ kết quả OCR
├── database.py               # Truy cập SQLite (users, invoices, invoice_items)
├── config.py                 # Cấu hình: cổng, ngôn ngữ OCR, giới hạn ảnh, đường dẫn
├── requirements.txt          # Danh sách thư viện cần cài
├── run.bat                   # Chạy nhanh trên Windows
├── run.sh                    # Chạy nhanh trên macOS / Linux
├── README.md
├── .gitignore                # [xác nhận còn tệp này]
├── templates/
│   ├── index.html            # Trang chính: tab Trích xuất hóa đơn và Lịch sử hóa đơn
│   ├── login.html            # Trang đăng nhập
│   └── register.html         # Trang đăng ký
├── static/
│   ├── style.css             # Giao diện
│   └── app.js                # Xử lý phía trình duyệt (JavaScript thuần)
├── tools/
│   ├── evaluate.py           # Chấm độ chính xác, ghi ra evaluation/report*.csv
│   ├── make_ground_truth.py  # Tạo tệp đáp án điền sẵn để chỉnh tay
│   ├── show_errors.py        # In văn bản OCR thô của một ảnh để tìm lỗi
│   └── make_samples.py       # Vẽ ảnh hóa đơn mẫu để chạy test
├── tests/
│   ├── test_api.py           # 20 ca kiểm thử: đăng nhập, API, tách dữ liệu theo người dùng
│   └── [các tệp test khác, nếu có]
├── evaluation/
│   ├── ground_truth.json     # Đáp án mẫu
│   ├── [các tệp đáp án thật ground_truth_*.json]
│   └── [các tệp kết quả report_*.csv]
├── sample_invoices/
│   ├── mau1_sieu_thi.png     # Ảnh mẫu tổng hợp, dùng cho test và demo
│   └── [3 ảnh mẫu còn lại]
├── [thư mục ảnh hóa đơn thật dùng để đánh giá]
├── data/                     # Tự tạo khi chạy, không đưa lên git
│   ├── invoices.db           # Cơ sở dữ liệu SQLite
│   └── secret_key.txt        # Khóa ký cookie đăng nhập
├── uploads/                  # Ảnh đã tải lên, tự tạo khi chạy [xác nhận đường dẫn trong config.py]
└── docs/
    └── images/               # extract.png, history.png, login.png, register.png
```

Ảnh hóa đơn đã tải lên được lưu vào thư mục đặt trong `config.py` và tự tạo khi chạy. Ảnh tải lên mà không được lưu thành hóa đơn sẽ bị dọn khi khởi động nếu quá 24 giờ.

## Kiểm thử và đánh giá

### Kiểm thử tự động

```powershell
pip install pytest
python -m pytest tests -q
```

Bộ test có 20 ca, đều đạt: đăng ký và đăng nhập, mật khẩu được băm, dữ liệu của người dùng này không lộ sang người dùng khác, và các API hóa đơn.

### Đánh giá độ chính xác

1. Gom ảnh hóa đơn thật vào một thư mục.
2. Tạo đáp án bằng `tools/make_ground_truth.py` rồi đối chiếu từng ô với ảnh gốc và sửa tay. Mẫu nằm ở `evaluation/ground_truth.json`.
3. Chạy `python tools/evaluate.py --images <thư mục ảnh> --truth <tệp đáp án>`.
4. Khi một ảnh sai, dùng `tools/show_errors.py` để xem văn bản OCR thô và tìm nguyên nhân.

Quy ước chấm: tổng tiền lấy theo số in trên hóa đơn; ảnh không in tên cửa hàng thì bỏ qua tiêu chí tên cửa hàng.

### Kết quả đánh giá

Số liệu đo trên 24 ảnh hóa đơn thật, chia thành 18 ảnh phát triển (dùng để tìm và sửa lỗi) và 6 ảnh để dành, chỉ chấm một lần sau khi đã khóa code.

| Tập | Ngày lập | Tổng tiền | Sản phẩm, recall | Sản phẩm, precision |
|---|---|---|---|---|
| Phát triển, nhóm 1 (5 ảnh) | 5/5 | 5/5 | 100% | 100% |
| Phát triển, nhóm 2 (13 ảnh) | 13/13 | 13/13 | 93,3% | 96,6% |
| Để dành (6 ảnh) | 6/6 | 6/6 | 76,5% | 81,2% |

Trên tập để dành, tên cửa hàng đúng 1/1 (chỉ một ảnh có in tên). Điểm sản phẩm trên tập để dành thấp hơn tập phát triển, nên con số 93,3% không nên coi là chất lượng chung. Ảnh trong `sample_invoices/` là ảnh tổng hợp, sạch, độ chính xác trên chúng không đại diện cho hóa đơn thật.

## Hạn chế đã biết

Mô hình nhận dạng tiếng Việt đôi khi bỏ mất dấu thanh, dấu mũ, làm tên sản phẩm lệch so với hóa đơn.

Mỗi ảnh mất khoảng 40 đến 80 giây vì chạy bằng CPU. Ứng dụng hợp với việc nhập hóa đơn từng cái một, chưa hợp với xử lý hàng loạt.

Tập thử nghiệm chỉ có 24 ảnh, chưa có hóa đơn dài hoặc nhiều trang. Hệ thống đọc một hóa đơn mỗi ảnh, không xử lý thuế hay phí phụ. Hóa đơn không in tên cửa hàng thì trường này để trống.

Web chỉ có người dùng thường, chưa có tài khoản quản trị.

## Xử lý sự cố

| Vấn đề | Cách xử lý |
|---|---|
| `pip install paddlepaddle` lỗi | Kiểm tra Python 64-bit, thử `python -m pip install --upgrade pip` rồi cài lại |
| Lần đầu chạy rất lâu hoặc lỗi tải mô hình | Cần Internet để tải mô hình, chờ 1 đến 2 phút |
| Báo lỗi `lang` | Đặt biến môi trường `OCR_LANG=latin` (hệ thống cũng tự thử `latin` rồi `en`) |
| Kết quả sai nhiều | Chụp lại ảnh thẳng, rõ, đủ sáng; sửa tay trên giao diện rồi lưu |
| Cổng 5000 bị chiếm | Đặt `PORT=5001` (PowerShell: `$env:PORT=5001` rồi `python app.py`) |
| Không cài được PaddleOCR | Tạm dùng Tesseract: cài Tesseract, chạy `pip install pytesseract`, đặt `OCR_ENGINE=tesseract` |

Nếu vẫn chưa được, gửi cho tác giả ảnh chụp thông báo lỗi trong cửa sổ lệnh.

## Hướng phát triển

Thử mô hình nhận dạng tiếng Việt khác hoặc tinh chỉnh mô hình hiện tại bằng ảnh hóa đơn tự thu thập. Chạy trên GPU hoặc dùng mô hình nhẹ hơn để rút ngắn thời gian. Thay phần luật trích xuất bằng mô hình học máy hiểu bố cục (LayoutLM, Donut). Thu thêm ảnh, nhất là hóa đơn dài và nhiều kiểu bố cục. Thêm tài khoản quản trị, phân loại chi tiêu theo nhóm hàng, biểu đồ theo tháng, và đóng gói bằng Docker.

## Tác giả

Nguyễn Ngọc Song Khuyên, lớp 24CNTT1, Khoa Toán Tin, Trường ĐH Sư phạm, ĐH Đà Nẵng.

Giảng viên hướng dẫn: TS. Trần Văn Hưng.

## Giấy phép

Mã nguồn thực hiện cho đồ án học tập, chưa chọn giấy phép. Vui lòng liên hệ tác giả trước khi tái sử dụng.
