# Lò Video

Công cụ xử lý video và âm thanh trên Windows, chạy hoàn toàn offline bằng FFmpeg.
Made by zolmkoz.

## Cài đặt trên Windows (làm một lần)

Nếu đã có file `Lò Video.exe` thì chỉ cần mở, không phải cài gì. Phần dưới dành cho người chạy hoặc build từ mã nguồn.

### Bước 1. Cài Python 3.14 (64-bit)

Tải tại https://www.python.org/downloads/windows/ rồi cài, hoặc mở PowerShell gõ:

```
py install 3.14
py -3.14 --version
```

Phải hiện `Python 3.14.x`. **Không dùng Python 3.15**: thư viện AI (`onnxruntime`) chưa có bản cho 3.15. Máy đang có 3.15 thì không cần gỡ, chỉ cần luôn gõ `py -3.14`.

### Bước 2. Giải nén mã nguồn

Giải nén vào một thư mục mới, ví dụ `C:\L-Video`. Không chép đè lên bản cũ. Trong thư mục phải thấy `lo_video.py`, `lovideo`, `assets`.

### Bước 3. Chép file đi kèm vào `assets`

| File | Lấy ở đâu | Thiếu thì |
|---|---|---|
| `ffmpeg.exe` | https://www.gyan.dev/ffmpeg/builds/ , tải `ffmpeg-release-essentials.zip`, lấy file trong thư mục `bin` | App không xử lý được video |
| `libmpv-2.dll` | https://github.com/shinchiro/mpv-winbuild-cmake/releases , tải `mpv-dev-x86_64-….7z` (không lấy bản `v3`), giải nén bằng 7-Zip | Không phát trực tiếp, không có Khung AI |
| `yolox_tiny.onnx` | Có sẵn trong gói | Không nhận dạng AI |
| `rnnoise.rnnn` | Có sẵn trong gói | Không khử ồn AI |
| `icon.ico` | Có sẵn trong gói | Không build được theo lệnh ở dưới |

### Bước 4. Cài thư viện

Mở thư mục mã nguồn, gõ `powershell` vào thanh địa chỉ rồi Enter. Chạy:

```
py -3.14 -m pip install pyinstaller tkinterdnd2 onnxruntime-directml numpy
```

Nếu trước đó đã cài `onnxruntime` (bản thường) cho 3.14, gỡ trước: `py -3.14 -m pip uninstall -y onnxruntime`.

### Bước 5. Chạy thử

```
py -3.14 lo_video.py
```

Kiểm tra: kéo một video vào được, mở Timeline phát được, bật **Khung AI** thấy dòng trạng thái ở góc dưới.

### Bước 6. Đóng gói thành file .exe

Đóng app đang mở, rồi chạy nguyên một dòng:

```
py -3.14 -m PyInstaller --noconfirm --clean --onefile --noconsole --name "Lò Video" --icon "assets\icon.ico" --collect-all tkinterdnd2 --collect-all onnxruntime --add-data "assets\yolox_tiny.onnx;." --add-binary "assets\ffmpeg.exe;." --add-binary "assets\libmpv-2.dll;." --add-data "assets\icon.ico;." --add-data "assets\rnnoise.rnnn;." lo_video.py
```

File kết quả là `dist\Lò Video.exe`. Chỉ cần gửi một file này. Shortcut cũ ngoài Desktop nhớ tạo lại để trỏ vào file mới.

## Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `No matching distribution found for onnxruntime` | Đang dùng Python 3.15. Dùng `py -3.14` |
| `No module named 'numpy'` khi quét AI | Chưa làm bước 4. Nếu chạy `.exe` thì cài xong phải build lại |
| AI ghi `(CPU)` thay vì card đồ hoạ | Vẫn dùng được. Kiểm tra đã cài `onnxruntime-directml` và cập nhật driver card |
| Không kéo thả được | Thiếu `tkinterdnd2`, cài rồi build lại |
| Timeline không có nút Phát | Thiếu `libmpv-2.dll` |
| Build báo không tìm thấy file trong `assets` | Kiểm tra tên file ở bước 3 |
| Windows cảnh báo khi mở `.exe` | Do file chưa có chữ ký số |

Mô hình nhận dạng: [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX) (Apache-2.0). `libmpv-2.dll` của shinchiro theo GPL, lưu ý khi phát hành.

## Cách dùng nhanh

1. Thêm file (bấm **Thêm file…** hoặc kéo thả).
2. Chọn chức năng ở thanh bên trái.
3. Bấm **▶ Bắt đầu**.

File gốc không bị ghi đè. Không chọn **Thư mục lưu** thì file mới nằm cạnh file gốc.

## Các chức năng

| Chức năng | Làm gì |
|---|---|
| Đổi âm thanh | Đổi mp3, m4a, wav… hoặc tách tiếng từ video |
| Đổi video | Đổi mp4, mkv, mov, webm và hạ độ phân giải |
| Dọc ↔ Ngang | Đổi khung cho TikTok, YouTube, Facebook |
| Tạo GIF | Lấy một đoạn video làm ảnh động |
| Timeline | Chỉnh sửa kiểu CapCut (xem bên dưới) |
| Ghép video | Ghép nối tiếp, hoặc nhiều camera trên một màn hình |
| Cắt / chia | Cắt một hay nhiều đoạn, chia đều |
| Rút gọn | Tua nhanh hoặc bỏ đoạn đứng yên của camera |
| Sửa & lọc | Sửa file lỗi, khử nhiễu, làm sáng, chống rung |
| Chữ & logo | Chèn chữ, logo, giờ quay |
| Che vùng | Làm mờ biển số, khuôn mặt (vùng cố định) |
| Nén video | Nén về dung lượng mong muốn để gửi |

## Timeline

Nút **Chữ & logo**: thêm chữ, logo, giờ quay, hiện theo khoảng giây. Mỗi mục là một khối trên 3 layer chữ: kéo để dời, kéo mép để đổi thời lượng, bấm đúp để sửa, `Del` để xoá. Hiện ngay trên khung xem trước (cần libmpv) và trong file xuất.

Nút **Xuất…**: xuất video (mp4, mkv, mov, webm), chỉ tiếng (mp3, m4a, wav), GIF, hoặc nén theo số MB.

**Sắp xếp video**

- V1 là đường chính. Kéo clip lên phía trên V1 thì V2, V3 hiện ra để xếp chồng; đường trống tự ẩn.
- Kéo file từ Windows thẳng vào timeline hoặc khung tệp bên trái.
- Kéo mép clip để cắt, kéo thân để đổi chỗ.
- Nút con mắt ở **V2 / V3** để ẩn hoặc hiện. **Hít mép** giúp clip tự dính vào nhau.

**Phím tắt**

| Phím | Tác dụng |
|---|---|
| `Space` | Phát / dừng |
| `S` | Chia clip |
| `Q` / `W` | Cắt bỏ đầu / đuôi |
| `Del` | Xoá clip |
| `M` | Ghim mốc sự việc |
| `I` / `O` | Đầu / cuối đoạn cần xuất theo giờ |
| `←` `→` | Nhích 0,1 giây (`Shift`: 1 giây, `Ctrl`: 5 giây) |
| `Home` / `End` | Về đầu / cuối |
| `Ctrl+Z` / `Ctrl+Y` | Hoàn tác / làm lại |
| `Ctrl+S` | Lưu dự án |
| `Ctrl+G` | Đi tới một thời điểm |
| `Ctrl` + lăn chuột | Trên khung hình: phóng to hình. Trên timeline: thu phóng thời gian |

**Xem và nghe**

- Chỉnh **Độ sáng**, **Gamma** khi xem. Tick **Áp vào file xuất** nếu muốn giữ.
- Nút **Âm thanh**: khử ồn AI và chuẩn âm lượng.
- Xem trực tiếp chỉ thấy và nghe đường trên cùng. Bấm **Dựng bản xem thử** để xem đúng bản ghép.

**Hậu kiểm camera**

- **Dò động ▸**: chọn độ nhạy, app quét các clip trên timeline và tự ghim mốc lúc có chuyển động.
- **Nhận dạng AI**: tìm người, xe máy, ô tô, xe buýt/tải đang di chuyển và tự ghim mốc.
- **Khung AI** (cạnh Chỉnh hình, cần libmpv): vẽ ô quanh người và xe trên khung xem trước, không ghi vào file xuất.
- **Cắt theo giờ**: gõ giờ đang thấy trên hình để khớp, rồi gõ lệnh như `8:51:03 đến 08h55p40s` hoặc `08:51 lấy 5 phút`.
- Bấm `M` để ghim mốc và ghi chú.
- **Danh sách mốc → Xuất đoạn đã ghim**: cắt từ file gốc, không nén lại, kèm file CSV ghi chú. Điểm đầu có thể lệch vài giây.
- Đoạn xuất từ mốc không áp độ sáng hay khử ồn.

## Cho người sửa code

- `lovideo/app/`: cửa sổ chính.
- `lovideo/ffmpeg/`: dựng lệnh FFmpeg.
- `lovideo/timeline/`: trình chỉnh sửa.
- `lovideo/player/`: trình phát mpv.
- `lovideo/ui/`: các thành phần giao diện.
- `tests/`: chạy bằng `py -3.14 -m unittest discover -s tests -t .`
