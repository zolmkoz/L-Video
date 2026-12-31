# Lò Video

Công cụ xử lý video và âm thanh trên Windows, chạy hoàn toàn offline bằng FFmpeg.
Made by zolmkoz.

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

- V1 là đường chính. Kéo clip lên V2 hoặc V3 để xếp chồng, đường trên che đường dưới.
- Kéo mép clip để cắt, kéo thân để đổi chỗ.
- Nút **V2 / V3** để ẩn hoặc hiện. **Hít mép** giúp clip tự dính vào nhau.

**Phím tắt**

| Phím | Tác dụng |
|---|---|
| `Space` | Phát / dừng |
| `S` | Chia clip |
| `Q` / `W` | Cắt bỏ đầu / đuôi |
| `Del` | Xoá clip |
| `M` | Ghim mốc sự việc |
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

- Bấm `M` để ghim mốc và ghi chú.
- **Danh sách mốc → Xuất đoạn đã ghim**: cắt từ file gốc, không nén lại, kèm file CSV ghi chú. Điểm đầu có thể lệch vài giây.
- Đoạn xuất từ mốc không áp độ sáng hay khử ồn.

## Chạy từ mã nguồn

Cần Python 3 và FFmpeg.

```
pip install tkinterdnd2
python lo_video.py
```

`tkinterdnd2` chỉ cần cho kéo thả.

## Đóng gói thành file .exe

Đặt các file vào thư mục `assets`:

| File | Ghi chú |
|---|---|
| `ffmpeg.exe` | Bắt buộc. Bản "essentials" cho nhẹ |
| `libmpv-2.dll` | Để xem trực tiếp trong Timeline |
| `rnnoise.rnnn` | Để khử ồn AI (có sẵn trong gói) |
| `icon.ico` | Biểu tượng app |

Lấy `libmpv-2.dll`: tải gói `mpv-dev-x86_64` ở trang Releases của `shinchiro/mpv-winbuild-cmake` trên GitHub rồi giải nén. Không chọn bản có chữ `v3` nếu muốn chạy được trên máy cũ.

Cài công cụ và build:

```
pip install pyinstaller tkinterdnd2
python -m PyInstaller --noconfirm --clean --onefile --noconsole --name "Lò Video" --icon "assets\icon.ico" --collect-all tkinterdnd2 --add-binary "assets\ffmpeg.exe;." --add-binary "assets\libmpv-2.dll;." --add-data "assets\icon.ico;." --add-data "assets\rnnoise.rnnn;." lo_video.py
```

File kết quả là `dist\Lò Video.exe`. Gửi một file này cho người khác là đủ.

## Lỗi thường gặp

- **Timeline không có nút ▶ Phát:** thiếu `libmpv-2.dll`.
- **Khử ồn không chạy:** thiếu `rnnoise.rnnn`.
- **Windows cảnh báo khi mở exe:** do exe không có chữ ký số.

## Cho người sửa code

- `lovideo/app/`: cửa sổ chính.
- `lovideo/ffmpeg/`: dựng lệnh FFmpeg.
- `lovideo/timeline/`: trình chỉnh sửa.
- `lovideo/player/`: trình phát mpv.
- `lovideo/ui/`: các thành phần giao diện.
- `tests/`: chạy bằng `python -m unittest discover -s tests -t .`
