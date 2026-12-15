# Lò Video v1.0

**Lò Video** là ứng dụng giao diện đồ họa (Tkinter) viết bằng Python, sử dụng **FFmpeg** để chuyển đổi, cắt/chia, ghép, đổi khung hình và nén âm thanh/video **hoàn toàn offline trên máy tính**. Ứng dụng hỗ trợ tăng tốc phần cứng (GPU) với cơ chế tự động rơi về CPU khi cần, hiển thị tiến độ và thời gian còn lại (ETA), tự động đặt tên file đầu ra để không ghi đè file cũ và lưu cấu hình người dùng tại `~/.lo_video.json`.

---

## 1. Yêu cầu hệ thống & Thư viện

### Yêu cầu cơ bản

* **Python 3.x** (kèm `tkinter` — mặc định có sẵn trên bản cài Python chuẩn của Windows).
* **FFmpeg** (`ffmpeg.exe` trên Windows hoặc `ffmpeg` trên hệ thống khác). Thứ tự tìm FFmpeg của app:
1. Thư mục đóng gói `_MEIPASS` (khi chạy file `.exe` build bằng PyInstaller) hoặc thư mục chứa file `.exe`.
2. Thư mục chứa file `lo_video.py` (khi chạy mã nguồn Python).
3. Biến môi trường hệ thống `PATH`.





### Thư viện Python tùy chọn

* **`tkinterdnd2`** *(tùy chọn)*: bật tính năng **kéo thả file** trực tiếp vào danh sách trong từng tab. Nếu chưa cài hoặc môi trường không hỗ trợ, app vẫn chạy bình thường và hiển thị ghi chú `(chưa bật kéo thả)`.
* **`winsound`** *(có sẵn trên Windows)*: phát âm thanh báo hiệu khi hoàn tất hoặc gặp lỗi nếu bật tùy chọn *Phát tiếng báo khi xong*.



---

## 2. Hướng dẫn cài đặt và chạy app

### Cách 1: Chạy trực tiếp từ mã nguồn Python

1. Tải file `lo_video.py` và đặt `ffmpeg.exe` (nếu có) vào cùng một thư mục hoặc thêm FFmpeg vào `PATH`.
2. *(Tùy chọn)* Đặt file biểu tượng `icon.ico` vào cùng thư mục tài nguyên/app nếu muốn dùng icon riêng thay cho biểu tượng nút phát mặc định.
3. *(Tùy chọn)* Cài đặt `tkinterdnd2` để hỗ trợ kéo thả file:
```bash
pip install tkinterdnd2

```


4. Chạy ứng dụng:
```bash
python lo_video.py
```[cite: 6]


```



### Cách 2: Đóng gói thành file `.exe` cho Windows bằng PyInstaller

Nếu muốn build thành một file `.exe` độc lập (ví dụ `Lò Video.exe`) kèm sẵn `ffmpeg.exe` và `icon.ico`:

1. Cài PyInstaller (và `tkinterdnd2` nếu dùng):
```bash
pip install pyinstaller tkinterdnd2

```


2. Đặt `lo_video.py`, `ffmpeg.exe` và `icon.ico` vào cùng thư mục dự án, sau đó chạy lệnh build:
```bash
python -m PyInstaller --noconsole --onefile --name "Lò Video" --icon "icon.ico" --collect-all tkinterdnd2 --add-binary "ffmpeg.exe;." --add-data "icon.ico;." lo_video.py

```


> **Lưu ý:** Khi chạy file `.exe`, app sẽ tự ưu tiên tìm `ffmpeg.exe` trong `_MEIPASS` hoặc thư mục chứa file `.exe`, đồng thời nạp `icon.ico` qua hàm `resource("icon.ico")`. Nếu thiếu FFmpeg, app sẽ hiện thông báo lỗi và thoát.
> 
> 



---

## 3. Hướng dẫn chi tiết các tính năng

### Quản lý danh sách file (dùng chung cho mọi tab)

Mỗi tab đều có thanh công cụ quản lý danh sách đầu vào:

* **Thêm file…**: chọn một hoặc nhiều file qua hộp thoại.
* **Kéo thả file** *(nếu có `tkinterdnd2`)*: kéo file thả trực tiếp vào bảng danh sách.
* **Bỏ file chọn / Xoá danh sách**: xóa các dòng đang chọn hoặc xóa toàn bộ danh sách của tab hiện tại.
* **▲ Lên / ▼ Xuống**: đổi thứ tự file (đặc biệt quan trọng ở tab **Ghép video**).
* Bảng hiển thị 3 cột: **Tên file**, **Thông tin** (độ phân giải/chiều dọc-ngang-vuông hoặc định dạng & tần số âm thanh, fps, thời lượng, dung lượng MB) và **Trạng thái** (`Chờ`, `Đang xử lý…`, `Xong ✓`, `Lỗi ✗`, `Đã huỷ`).



---

### Chi tiết 7 tab chức năng

#### 1. Âm thanh (`audio`)

* **Công dụng**: chuyển đổi qua lại giữa các định dạng âm thanh hoặc tách tiếng từ file video.
* **Định dạng hỗ trợ**: `mp3`, `m4a`, `wav`, `ogg`, `opus`, `flac`.
* **Tùy chọn**:
* **Đổi sang**: chọn định dạng đầu ra (`-vn` để bỏ luồng hình khi xuất âm thanh).
* Chịu tác động bởi mức **Chất lượng** ở thanh cài đặt chung.





#### 2. Đổi video (`video`)

* **Công dụng**: đổi định dạng và/hoặc hạ độ phân giải video.
* **Định dạng hỗ trợ**: `mp4`, `mkv`, `mov`, `webm`.
* **Tùy chọn**:
* **Đổi sang**: chọn định dạng đầu ra (`webm` dùng VP9 + Opus; các định dạng khác dùng H.264 `yuv420p` + AAC).
* **Độ phân giải**: `Giữ nguyên`, `1080p`, `720p`, `480p` (chỉ hạ nếu chiều cao gốc lớn hơn mức chọn, giữ nguyên tỉ lệ khung hình).
* **Đổi nhanh (không nén)**: sao chép trực tiếp luồng hình/tiếng (`-c copy`) không nén lại.





#### 3. Dọc ↔ Ngang (`orient`)

* **Công dụng**: chuyển đổi khung hình video cho các nền tảng như TikTok, YouTube, Facebook.
* **Tùy chọn**:
* **Chuyển sang**: `Dọc 9:16` (đuôi `_doc`), `Ngang 16:9` (đuôi `_ngang`), `Vuông 1:1` (đuôi `_vuong`).
* **Lấp khung**:
* `Nền mờ`: phóng to lấp đầy khung làm nền mờ (`boxblur=20:3`) và đặt video gốc sắc nét ở giữa.
* `Viền đen`: thu nhỏ vừa khung và thêm viền đen (`pad`).
* `Cắt vừa khung`: phóng to và cắt (`crop`) lấp đầy toàn khung hình.


* **Độ phân giải**: `1080p`, `720p`, `480p` (tính theo cạnh ngắn của tỉ lệ đã chọn).





#### 4. Tạo GIF (`gif`)

* **Công dụng**: trích một đoạn video thành ảnh động GIF lặp vô hạn (`-loop 0`, `fps=12`, chiều rộng tối đa `480px` bằng `lanczos`, tạo bảng màu tối ưu với `palettegen` + `paletteuse`).
* **Tùy chọn**:
* **Bắt đầu (giây)**: thời điểm bắt đầu (hỗ trợ số giây hoặc định dạng thời gian).
* **Độ dài (giây)**: độ dài đoạn GIF muốn tạo (mặc định `5`).





#### 5. Ghép video (`merge`)

* **Công dụng**: ghép nhiều video theo thứ tự từ trên xuống thành một file (cần ít nhất **2 file**).
* **Tùy chọn**:
* **Độ phân giải**: `Giữ nguyên`, `1080p`, `720p`, `480p`.
* **Ghép nhanh (các file phải cùng thông số)**: dùng `concat` demuxer với `-c copy` (chỉ áp dụng khi các file có cùng codec video, kích thước khung hình, fps và thông số âm thanh; nếu khác thông số sẽ báo lỗi để bạn bỏ tick).
* Khi **không** tick *Ghép nhanh*: chuẩn hóa kích thước, thêm viền đen nếu lệch tỉ lệ, đồng bộ fps và âm thanh stereo `48000 Hz` (tạo luồng âm thanh im lặng nếu video gốc không có tiếng), xuất file `*_ghep.mp4`.





#### 6. Cắt / chia (`cut`)

* **Công dụng**: cắt một hay nhiều đoạn, hoặc chia video thành các phần.
* **Định dạng thời gian nhập**: số giây (ví dụ `90`), `phút:giây` (ví dụ `1:30`) hoặc `giờ:phút:giây`.
* **4 Chế độ**:
1. **Cắt một đoạn (Từ - Đến)**: nhập *Từ* và *Đến* (ví dụ `0:00` đến `0:30`).
2. **Cắt nhiều đoạn**: nhập các khoảng cách nhau bởi dấu `;`, xuống dòng hoặc `, ` (ví dụ `0:10-0:40; 1:20-2:00`).
3. **Chia thành N phần bằng nhau**: nhập số nguyên từ `2` đến `500` vào ô *Chia thành*.
4. **Chia mỗi phần dài X**: nhập độ dài mỗi phần (tối thiểu `1` giây; mặc định `10:00` = 10 phút).


* **Tùy chọn bổ sung**:
* **Xem trước & chọn điểm cắt…**: mở cửa sổ xem từng khung hình (`640x360`), dùng thanh trượt, phím `←` / `→` hoặc các nút bước nhảy `5 giây`, `1 giây`, `0,1 giây` để đặt **Bắt đầu / Kết thúc**, sau đó bấm *Dùng cho ô Từ / Đến* hoặc *➕ Thêm đoạn vào danh sách*.
* **Cắt chính xác (chậm hơn)**: nếu bỏ tick, app cắt nhanh không nén lại nhưng điểm cắt có thể lệch vài giây; nếu tick, app nén lại H.264/AAC để cắt chuẩn xác hơn.





#### 7. Nén video (`zip`)

* **Công dụng**: nén video về dung lượng xấp xỉ mức MB mong muốn để tiện gửi qua Zalo, email.
* **Tùy chọn**:
* **Dung lượng mong muốn (MB)**: nhập số MB lớn hơn `0` (mặc định `25`). App tự tính bitrate video (dành `96 kbps` cho âm thanh nếu có, hệ số an toàn `0.92`) và tự hạ độ phân giải xuống `720p` hoặc `480p` nếu bitrate tính ra thấp để giảm vỡ hình. Xuất file `*_nen.mp4`.





---

### Cài đặt chung & Điều khiển ở cuối cửa sổ

* **Thư mục lưu…**: chọn thư mục xuất file. Nếu để trống, file xuất sẽ lưu cùng thư mục với file gốc. Mọi file xuất đều dùng quy tắc tự thêm hậu tố `_1`, `_2`… nếu trùng tên để không ghi đè file có sẵn.
* **Dùng card đồ họa (GPU)**: khởi động ứng dụng sẽ tự dò thử `NVIDIA` (`h264_nvenc`), `Intel` (`h264_qsv`), `AMD` (`h264_amf`). Khi thực thi nén H.264, app thử lần lượt các GPU khả dụng trước và luôn có **CPU** làm phương án dự phòng cuối cùng.
* **Chất lượng**: `Nhỏ gọn`, `Cân bằng` (mặc định), `Cao (chậm hơn)` — áp dụng cho các tác vụ nén lại (đổi video, ghép, cắt chính xác, dọc ↔ ngang, âm thanh).
* **Phát tiếng báo khi xong**: bật/tắt âm báo khi hoàn tất hoặc lỗi.
* **▶ Bắt đầu / Huỷ / Mở thư mục / Giới thiệu**: chạy tác vụ, dừng tiến trình FFmpeg đang chạy, mở nhanh thư mục chứa file vừa xuất (trên Windows) và xem thông tin phiên bản.
