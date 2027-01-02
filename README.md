# Lò Video

Công cụ chuyển đổi, cắt, ghép, dựng video và âm thanh trên Windows. Xử lý hoàn toàn trên máy bằng FFmpeg, không tải file lên mạng.

Phiên bản 2.24 · Made by zolmkoz

## Mục lục

- [Dùng bản .exe](#dùng-bản-exe)
- [Cách dùng nhanh](#cách-dùng-nhanh)
- [Các chức năng](#các-chức-năng)
- [Timeline](#timeline)
- [Chạy từ mã nguồn](#chạy-từ-mã-nguồn)
- [Build file .exe](#build-file-exe)
- [Lỗi thường gặp](#lỗi-thường-gặp)
- [Cho người sửa code](#cho-người-sửa-code)
- [Giấy phép thành phần đi kèm](#giấy-phép-thành-phần-đi-kèm)

## Dùng bản .exe

Mở `Lò Video.exe`, không cần cài Python hay FFmpeg. Vì file chưa có chữ ký số, Windows có thể cảnh báo ở lần mở đầu.

## Cách dùng nhanh

1. Thêm file: bấm **Thêm file…** hoặc kéo thả. Trang chủ sẽ gợi ý việc nên làm theo file đã thêm.
2. Chọn chức năng ở thanh bên trái.
3. Chỉnh tuỳ chọn rồi bấm **▶ Bắt đầu**.

File gốc không bị ghi đè. Để trống ô **Lưu vào** thì file mới nằm cạnh file gốc.

### Tuỳ chọn chung (thanh dưới cửa sổ)

| Tuỳ chọn | Ý nghĩa |
|---|---|
| Dùng GPU | Nén video bằng card đồ hoạ nếu app dò được |
| Chất lượng | `Nhỏ gọn`, `Cân bằng` (mặc định), `Cao (chậm hơn)` |
| Chạy cùng lúc | Xử lý 1 hoặc 2 file một lượt |
| Báo tiếng khi xong | Phát tiếng khi hoàn tất |
| Lịch sử | Xem lại các lần xuất |
| Thêm ▾ | Thêm/gỡ app khỏi menu **Gửi tới** của Windows, xem Giới thiệu |

Cài đặt được lưu ở `%USERPROFILE%\.lo_video.json`.

## Các chức năng

| Chức năng | Làm gì |
|---|---|
| Âm thanh | Đổi sang mp3, m4a, wav, ogg, opus, flac hoặc tách tiếng từ video; chuẩn hoá âm lượng |
| Đổi video | Đổi sang mp4, mkv, mov, webm; hạ xuống 1080p, 720p, 480p; đổi nhanh không nén |
| Dọc/Ngang | Đổi khung 9:16, 16:9, 1:1; có mẫu cho TikTok, YouTube, Facebook |
| GIF | Cắt một đoạn thành ảnh động, giới hạn được dung lượng |
| Timeline | Dựng nhiều lớp (xem mục bên dưới) |
| Ghép video | Nối tiếp, hoặc xếp 2–5 camera trên một màn hình, căn theo giờ quay, chọn hay trộn tiếng |
| Cắt / chia | Cắt một hoặc nhiều đoạn, chia N phần, chia theo độ dài |
| Rút gọn | Tua nhanh (2x đến 100x) hoặc bỏ đoạn đứng yên. Video ra không có tiếng |
| Sửa & lọc | Sửa file lỗi, khử nhiễu hình và tiếng, làm sáng video tối, chống rung |
| Chữ & logo | Chèn giờ quay, chữ, logo |
| Che vùng | Làm mờ, mosaic hoặc phủ đen vùng cố định suốt video |
| Nén | Nén về dung lượng mong muốn; mẫu 5, 10, 25 MB |

Cắt không tick **Cắt chính xác** thì rất nhanh, không giảm chất lượng, nhưng điểm cắt có thể lệch vài giây.

## Timeline

### Sắp xếp clip

- **V1** là đường chính. Kéo clip lên trên V1 để xếp chồng ở **V2**, **V3**.
- Kéo file từ Windows thẳng vào timeline hoặc khung tệp.
- Kéo mép clip để cắt, kéo thân để đổi chỗ.
- Nút con mắt ẩn/hiện V2, V3. **Hít mép** giúp clip dính sát nhau.

### Xem trước

- **▶ Phát**, chọn tốc độ và âm lượng (cần libmpv).
- **Chỉnh hình**: độ sáng, gamma, phóng to. Tick **Áp vào file xuất** để giữ độ sáng và gamma.
- Xem trực tiếp chỉ có hình và tiếng của đường trên cùng. Bấm **Dựng bản xem thử** để xem đúng bản ghép.
- Nút **Âm thanh**: khử ồn AI và chuẩn âm lượng.

### Chữ, logo, giờ quay

Mỗi mục là một khối trên layer chữ: kéo để dời, kéo mép để đổi thời lượng, bấm đúp để sửa.

### Xem lại camera

- **Dò động**: tự ghim mốc lúc có chuyển động.
- **Nhận dạng AI**: tìm người, xe máy, ô tô, xe buýt/tải đang di chuyển.
- **Khung AI**: vẽ ô quanh đối tượng trên khung xem trước, không ghi vào file xuất.
- **Cắt theo giờ**: gõ đoạn cần lấy (`21:11:11 lấy 2 phút`) rồi bấm **Cắt**, app đọc giờ in trên hình (OCR). Đọc sai thì **Khoanh vùng giờ**, hoặc tự khớp giờ ở ô 1. Giờ trên hình phải chạy tiến; video bị chèn đoạn hay chỉnh lùi giờ có thể bị cắt sai, hãy xem lại kết quả.
- **Xem lại & cắt theo giờ** (nhóm CAMERA ở thanh bên) mở timeline kèm sẵn bảng cắt.
- **Quét toàn bộ** đọc giờ mỗi giây và báo các chỗ giờ bị nhảy. Đoạn chèn ngắn khoảng 1 giây có thể lọt; đây không phải công cụ giám định.
- **Xuất nhiều đoạn** mặc định cắt chính xác (có nén). Tick **Nhanh** để không nén, đầu đoạn có thể lệch vài giây.
- Việc chạy lâu (AI, dò động, đọc giờ, xuất đoạn) có thanh tiến độ và nút **Dừng** ở đáy cửa sổ.
- Lỗi của bản exe được ghi vào `%USERPROFILE%\lo_video_loi.log`.
- Dự án được tự lưu tạm mỗi 30 giây, app hỏi khôi phục nếu lần trước bị tắt ngang.
- `M` ghim mốc kèm ghi chú; **Xuất đoạn đã ghim…** cắt ra từ file gốc.

### Phím tắt

| Phím | Tác dụng |
|---|---|
| `Space` | Phát / dừng |
| `S` | Chia clip |
| `Q` / `W` | Cắt bỏ đầu / đuôi tới đầu đọc |
| `Del` | Xoá clip |
| `M` | Ghim mốc |
| `I` / `O` | Đầu / cuối đoạn cần xuất |
| `←` `→` | Nhích 0,1 giây (`Shift`: 1 giây, `Ctrl`: 5 giây) |
| `Home` / `End` | Về đầu / cuối |
| `+` / `-` | Thu phóng timeline |
| `Ctrl` + lăn chuột | Phóng to hình hoặc thu phóng timeline |
| `Ctrl+Z` / `Ctrl+Y` | Hoàn tác / làm lại |
| `Ctrl+S` | Lưu dự án |
| `Ctrl+G` | Đi tới một thời điểm |

## Chạy từ mã nguồn

### 1. Cài Python 3.14 (64-bit)

```powershell
py install 3.14
py -3.14 --version
```

Hoặc tải tại https://www.python.org/downloads/windows/. Không dùng 3.15 vì `onnxruntime` chưa có bản cho phiên bản này.

### 2. Chuẩn bị thư mục `assets`

| File | Nguồn | Nếu thiếu |
|---|---|---|
| `ffmpeg.exe` | [gyan.dev](https://www.gyan.dev/ffmpeg/builds/): `ffmpeg-release-essentials.zip`, thư mục `bin` | App không chạy được |
| `libmpv-2.dll` | [mpv-winbuild-cmake](https://github.com/shinchiro/mpv-winbuild-cmake/releases): `mpv-dev-x86_64-….7z`, không lấy bản `v3` | Không phát trực tiếp, không có Khung AI |
| `yolox_tiny.onnx` | Có sẵn | Không nhận dạng AI |
| `ocr_rec.onnx` | Có sẵn | Không đọc được giờ trên hình |
| `rnnoise.rnnn` | Có sẵn | Không khử ồn AI |
| `icon.ico` | Có sẵn | Không build được theo lệnh bên dưới |
| `font.ttf` (tuỳ chọn) | Tự thêm | Dùng phông của Windows |

### 3. Cài thư viện

Mở PowerShell tại thư mục chứa `lo_video.py`:

```powershell
py -3.14 -m pip uninstall -y onnxruntime
py -3.14 -m pip install -r requirements.txt
```

Lệnh đầu gỡ bản `onnxruntime` thường (nếu có) để không xung đột với bản DirectML.

### 4. Chạy

```powershell
py -3.14 lo_video.py
```

## Build file .exe

Đóng app đang mở, rồi dán nguyên khối sau vào PowerShell:

```powershell
py -3.14 -m PyInstaller --noconfirm --clean --onefile --noconsole `
  --name "Lò Video" `
  --icon "assets\icon.ico" `
  --collect-all tkinterdnd2 `
  --exclude-module sympy `
  --exclude-module onnxruntime.transformers `
  --exclude-module onnxruntime.tools `
  --exclude-module onnxruntime.quantization `
  --add-data "assets\yolox_tiny.onnx;." `
  --add-data "assets\rnnoise.rnnn;." `
  --add-data "assets\icon.ico;." `
  --add-binary "assets\ffmpeg.exe;." `
  --add-binary "assets\libmpv-2.dll;." `
  --add-data "assets\ocr_rec.onnx;." `
  lo_video.py
```

Dấu `` ` `` ở cuối dòng là ký tự nối dòng, sau nó không được có khoảng trắng.

Kết quả: `dist\Lò Video.exe`. Chỉ cần gửi một file này.

| Tham số | Tác dụng |
|---|---|
| `--onefile` | Gói tất cả vào một file exe |
| `--noconsole` | Không hiện cửa sổ dòng lệnh |
| `--collect-all tkinterdnd2` | Gom đủ thành phần kéo thả |
| `--exclude-module …` | Bỏ các phần không dùng để giảm dung lượng |
| `--add-data`, `--add-binary` | Nhúng mô hình, icon, FFmpeg, libmpv |

Nếu có thêm `assets\font.ttf` và muốn nhúng, thêm `--add-data "assets\font.ttf;."`.

### Kiểm tra sau khi build

- [ ] Mở được app, đúng icon
- [ ] Kéo thả được file
- [ ] Timeline phát được video
- [ ] Xuất được một video
- [ ] Khử ồn AI hoạt động
- [ ] **Nhận dạng AI** và **Khung AI** chạy được, xem dòng trạng thái báo card đồ hoạ hay CPU

## Lỗi thường gặp

Lỗi của app được ghi vào `%USERPROFILE%\lo_video_loi.log`.

| Hiện tượng | Cách xử lý |
|---|---|
| App đóng ngay hoặc lỗi không rõ | Build lại không có `--noconsole`, chạy exe từ PowerShell để xem lỗi |
| `No matching distribution found for onnxruntime` | Đang dùng Python 3.15, chuyển sang `py -3.14` |
| `No module named 'numpy'` khi quét AI | Cài thư viện ở bước 3 rồi build lại |
| AI báo CPU thay vì card đồ hoạ | Vẫn dùng được; kiểm tra `onnxruntime-directml` và driver |
| Không kéo thả được | Cài `tkinterdnd2` rồi build lại |
| Timeline không có nút Phát | Thiếu `libmpv-2.dll` |
| Build không tìm thấy file trong `assets` | Kiểm tra đúng tên file |
| `PermissionError` ở `set_exe_build_timestamp` | Nếu cuối log vẫn có `Build complete!` thì bỏ qua |

## Cho người sửa code

```
lo_video.py        điểm khởi động
lovideo/
  main.py          dựng cửa sổ, tìm FFmpeg
  config.py        phiên bản, cài đặt, mức chất lượng
  choices.py       danh sách lựa chọn trên giao diện
  paths.py         tìm file đi kèm
  app/             cửa sổ chính
  ffmpeg/          dựng lệnh FFmpeg
  timeline/        trình dựng timeline
  player/          trình phát mpv
  ui/              thành phần giao diện
tests/             kiểm thử
assets/            file đi kèm
```

### Kiểm thử tự động

```powershell
powershell -ExecutionPolicy Bypass -File .\test.ps1
```

Cần Python 3.14, `numpy`, `onnxruntime` và `ffmpeg` (trong PATH hoặc `assets`). Một số test mở cửa sổ thật, đừng bấm chuột vào đó khi đang chạy. Test dùng thư mục tạm, không đụng cài đặt và dự án của bạn. Thiếu `libmpv` thì các test phát video được bỏ qua.

Trên GitHub, `.github/workflows/test.yml` tự chạy test mỗi lần `push`; xem kết quả ở tab **Actions**.

Không nên đưa `__pycache__/`, `build/`, `dist/`, `*.spec`, `ffmpeg.exe`, `libmpv-2.dll` vào git.

## Giấy phép thành phần đi kèm

Mã nguồn Lò Video: GPL-3.0, xem `LICENSE`.

- Mô hình OCR (PaddleOCR / RapidOCR): Apache-2.0.
- [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX): Apache-2.0.
- FFmpeg và libmpv: các bản build ở trên theo GPL, lưu ý điều kiện khi phát hành lại file exe.
