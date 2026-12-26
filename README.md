# Lò Video v2.2

**Lò Video** là ứng dụng giao diện đồ họa (Tkinter) viết bằng Python, sử dụng **FFmpeg** để chuyển đổi, cắt/chia, ghép, đổi khung hình và nén âm thanh/video **hoàn toàn offline trên máy tính**. Ứng dụng hỗ trợ tăng tốc phần cứng (GPU) với cơ chế tự động rơi về CPU khi cần, hiển thị tiến độ và thời gian còn lại (ETA), tự động đặt tên file đầu ra để không ghi đè file cũ và lưu cấu hình người dùng tại `~/.lo_video.json`.

---

## Có gì mới trong v2.2

* **Giao diện trình chỉnh sửa làm lại theo kiểu CapCut** (nền tối, nút phẳng):
  * **Khung xem trước rộng**, chiếm phần lớn cửa sổ và tự co giãn theo cỡ cửa sổ; video luôn nằm giữa, lấp đầy chiều cao khung.
  * **Bảng thông tin hẹp** bên phải (clip đang chọn, Khung ra / Độ phân giải / Lấp khung, nút xem thử). Kéo **thanh chia** giữa các vùng để đổi cỡ: giữa khung xem trước và bảng thông tin, và giữa phần trên với timeline.
  * Thanh trên cùng gọn: *Thêm clip*, *Thêm file đã tick*, *Mở / Lưu dự án* và nút chính **Xuất video…**. Hàng công cụ sửa (Chia, Cắt trái/phải, Xoá, Hoàn tác / Làm lại) nằm ngay trên timeline, kèm **thanh trượt thu phóng**.
  * Thời gian hiện tại màu xanh ngọc cạnh tổng thời lượng, thanh điều khiển phát ở giữa (Phát, nhích 0,1 / 1 giây), tốc độ và âm lượng ở bên phải; clip đang chọn viền trắng, đầu đọc màu trắng.
  * **Ô Đi tới** (hoặc **Ctrl+G**): gõ `1:23:45`, `83:45` hoặc số giây rồi Enter để nhảy thẳng tới điểm đó.
* **Timeline dài hơn 24 giờ:**
  * Thu phóng xuống tới 0,005 điểm ảnh/giây nên cả video 24 giờ vẫn vừa một màn hình; thước thời gian hiện đủ giờ (ví dụ `24:30:00`), đồng hồ hiện dạng `25:00:06.0`.
  * File dài hơn 20 phút: ảnh thu nhỏ **trích theo nhu cầu**, chỉ những ô đang nhìn thấy (mỗi ô một lần tua nhanh), ô cuộn ra khỏi màn hình thì bỏ nên không phải giải mã cả file.
  * Chỉ vẽ phần đang nhìn thấy nên kéo và thu phóng vẫn mượt dù timeline rộng hàng chục triệu điểm ảnh.
  * **Dựng bản xem thử** của timeline rất dài chỉ lấy 3 phút tính từ đầu đọc (có ghi chú trên thanh trạng thái). Xem trực tiếp bằng mpv thì không bị giới hạn.
  * Đã kiểm thử bằng file giả lập 25 giờ: tải, thu phóng vừa khít, nhảy tới 24:30:00, chia, cắt, xuất một đoạn nhỏ, lưu / mở dự án.
  * Lưu ý: xuất cả nhiều giờ video vẫn phải nén lại nên mất thời gian thực tế; với đoạn dài, hãy dùng *Chia* và *Cắt* để chỉ xuất phần cần thiết.
* Sửa lỗi cửa sổ hình của mpv giữ nguyên kích thước cũ sau khi nạp lại timeline hoặc khi đổi cỡ cửa sổ: app giờ chủ động đưa nó về đúng cỡ khung xem trước.

## Có gì mới trong v2.1

* **Xem trước timeline phát trực tiếp ngay trong cửa sổ chỉnh sửa** (nhúng bộ phát mpv, file `mpvplayer.py`):
  * Nút **▶ Phát / ❚❚ Dừng** (phím **Space**), đầu đọc chạy theo thời gian thực và tự cuộn theo, **Tốc độ** 0,5x–2x, **Âm lượng**.
  * Tua tức thì và chính xác từng khung hình: bấm hoặc kéo trên thước thời gian, hoặc dùng các nút nhích 0,1 / 1 giây. Kéo tua khi đang phát thì tạm dừng rồi tự phát tiếp.
  * **▶ Phát clip chọn** chỉ phát đúng clip đang chọn rồi dừng ở khung cuối của clip.
  * Sửa timeline (chia, cắt, xoá, đổi thứ tự…) thì dừng phát và nạp lại timeline mới.
  * Khung xem trước hiện khung gốc của từng clip (có thể có viền đen); file xuất vẫn theo **Khung ra** và **Lấp khung** bạn chọn. Muốn xem đúng kết quả cuối thì bấm **Dựng bản xem thử**.
* **Cần file `libmpv-2.dll` (không bắt buộc):** không có file này thì trình chỉnh sửa tự dùng cách cũ (khung hình tĩnh + *Dựng bản xem thử*), mọi chức năng khác không đổi. Cách lấy:
  1. Vào trang Releases của một bản dựng mpv cho Windows (ví dụ `shinchiro/mpv-winbuild-cmake` hoặc `zhongfly/mpv-winbuild` trên GitHub).
  2. Tải gói `mpv-dev-x86_64-….7z` (hoặc bản `mpv-dev-lgpl-x86_64-….7z`). **Không** chọn bản có chữ `v3` trừ khi chắc CPU hỗ trợ AVX2.
  3. Giải nén, lấy file `libmpv-2.dll`.
  4. Đặt file đó **cạnh `Lò Video.exe`** (không cần build lại), hoặc thêm `--add-binary "libmpv-2.dll;."` vào lệnh build để nhúng vào exe.
* Không cần cài thêm gói Python nào: `mpvplayer.py` gọi thẳng libmpv bằng `ctypes`. Đặt biến môi trường `LOV_NO_MPV=1` để tắt mpv khi cần gỡ lỗi.
* Lưu ý giấy phép: gói libmpv phổ biến được dựng cùng FFmpeg bản GPL nên cũng theo GPL; bản `lgpl` ít ràng buộc hơn nếu bạn định phát hành app cho người khác. Đây là thông tin tham khảo, không phải tư vấn pháp lý.
* Nếu cửa sổ xem trước không nhận phím tắt sau khi bấm vào vùng hình, bấm vào timeline một lần để trả lại phím tắt; mọi thao tác đều có nút bấm tương ứng.

## Có gì mới trong v2.0

* **Tab mới Timeline (chỉnh sửa kiểu timeline):** bấm **Mở trình chỉnh sửa timeline…** để mở cửa sổ riêng (mã nguồn tách thành file `timeline.py`). Các file đang tick ☑ trong danh sách được đưa vào timeline sẵn.
  * **Kéo mép clip** để cắt đầu/đuôi, **kéo thân clip** để đổi thứ tự (thanh vàng báo chỗ sẽ thả), **kéo đầu đọc đỏ** hoặc bấm lên thước thời gian để tua.
  * **Chia (S)** tại đầu đọc, **Cắt trái (Q)** / **Cắt phải (W)** bỏ phần đầu/đuôi clip tới đầu đọc, **Xoá (Del)** (các clip sau tự dồn lên), **Hoàn tác / Làm lại** (Ctrl+Z / Ctrl+Y, 100 bước).
  * Mỗi clip có dải **ảnh thu nhỏ**; ô xem trước hiện đúng khung hình tại đầu đọc. Phím ← → nhích 0,1 giây, Shift 1 giây, Ctrl 5 giây; Ctrl + cuộn chuột hoặc nút ＋ － để thu phóng, **Vừa khít** để thấy toàn bộ.
  * **Phát thử toàn bộ / Phát clip chọn:** dựng nhanh một bản 480p rồi mở bằng trình phát mặc định của máy (chưa phát thời gian thực ngay trong cửa sổ).
  * **Xuất video…** dùng chung hệ thống xử lý của app: tiến độ, card đồ hoạ, mức Chất lượng, Lịch sử xuất, nút Huỷ. Chọn **Khung ra** (theo clip đầu tiên / ngang / dọc / vuông), **Độ phân giải** và **Lấp khung** (mặc định *Nền mờ*) khi các clip khác kích thước. File ra: `*_bientap.mp4`.
  * **Lưu / Mở dự án** (`.lovproj`) để chỉnh sửa tiếp lần sau; đóng cửa sổ khi chưa lưu thì app hỏi.
  * Các clip liền kề cắt từ cùng một file mà không bỏ phần nào được gộp lại lúc xuất; mỗi lần xuất tối đa 80 đoạn.
* Thanh bên và hàng tab được thu gọn khoảng cách để đủ chỗ cho tab mới trên màn hình 1366×768.
* Ảnh xem trước (cắt, che vùng, timeline) đọc được cả video camera HEVC bị lỗi `PPS id out of range`.

## Có gì mới trong v1.9

* **Chữ & logo → Hiện giờ quay** có thêm ô **Giờ lấy từ**: *Tên file (mặc định, như cũ)* hoặc *Tự nhập*. Chọn *Tự nhập* thì hiện hàng gõ **ngày / tháng / năm / giờ / phút / giây** (điền sẵn giờ hiện tại); đó là giờ ở khung hình đầu tiên, đồng hồ chạy theo video. Tick **Các file nối tiếp nhau** (mặc định bật): với nhiều file được tick, file sau bắt đầu ngay sau khi file trước kết thúc, theo thứ tự trong danh sách; bỏ tick thì mọi file đều bắt đầu từ giờ đã gõ.

## Có gì mới trong v1.8

* **Lịch sử xuất file** (nút **Lịch sử** ở hàng nút dưới cùng): 50 lần gần nhất, mới nhất ở trên; đầy thì tự bỏ mục cũ nhất, lưu qua các lần mở app (`~/.lo_video_history.json`). Mỗi dòng gồm kết quả (✓ / ✗ / ⏹), giờ, chức năng, file gốc → file ra, dung lượng trước → sau, card đã dùng và thời gian xử lý.
* **Bấm đúp** một dòng: mở thư mục và chọn sẵn file đã xuất (dòng lỗi thì xem chi tiết). **Chuột phải:** Hiện trong thư mục, Mở video, Sao chép đường dẫn, Thử lại, Xoá khỏi lịch sử. File đã bị di chuyển hoặc xoá thì dòng chuyển xám, vẫn mở được thư mục chứa nó. Nút **Xoá mục đã hoàn tất** (giữ lại mục lỗi) và **Xoá hết**.
* **Cột Trạng thái** trong danh sách bấm được: **Xong ✓** nhảy tới file đã xuất, **Lỗi ✗** hiện chi tiết lỗi. Nút **Mở thư mục** cũng chọn sẵn file vừa xuất.
* **Tên card đồ hoạ đầy đủ** (ví dụ *NVIDIA GeForce RTX 3050*) hiện ở ô tick GPU, ở dòng trạng thái và trong lịch sử.

## Có gì mới trong v1.7

* **Hai kiểu giao diện, tự chọn:** *Hiện đại* (thanh chức năng bên trái, màu phẳng) và *Cổ điển* (hàng tab ngang phía trên, màu hệ thống Windows, bố cục vùng dưới như bản đầu). Đổi trong nút **Thêm ▾ → Giao diện**; app hỏi khởi động lại và mở lại đúng danh sách file. Tính năng hai kiểu giống hệt nhau, kể cả danh sách file dùng chung có ô tick.
* **Sửa lỗi video camera HEVC báo `PPS id out of range` / `dimensions not set` / `Could not write header`:** FFmpeg mặc định chỉ dò 5 MB hoặc 5 giây đầu file để tìm thông tin mã hoá; video camera chỉ có thông tin này ở nhóm khung hình kế tiếp nên thất bại. App giờ dò sâu hơn (100 MB) ở mọi tác vụ và khi đọc thông tin file.
* Thông báo lỗi dễ hiểu hơn cho các lỗi hay gặp (thiếu thông tin mã hoá, MP4 mất phần cuối, file hỏng, đầy ổ đĩa, không ghi được), kèm chi tiết kỹ thuật để tra cứu.

## Có gì mới trong v1.6 (bố trí lại giao diện)

* **Một danh sách file dùng chung** cho mọi chức năng: thêm hoặc kéo thả video một lần, chuyển sang chức năng nào cũng thấy đủ file. Danh sách luôn nằm phía trên, tuỳ chọn nằm phía dưới.
* **Cột tick ☑** đầu mỗi dòng: chỉ những file được tick mới được xử lý. File mới thêm mặc định được tick. Bấm ô ☑/☐ hoặc phím Cách để đổi; bấm tiêu đề cột ☑ để tick/bỏ tick tất cả; menu **Tick ▾** có thêm "Đảo tick". Góc phải thanh công cụ hiện "Đã tick x/y file".
* **Ghép video / nhiều camera** lấy các file đã tick theo thứ tự trong danh sách; các chức năng còn lại xử lý lần lượt từng file đã tick. **Xem trước** (Cắt, Che vùng) dùng dòng đang bấm chọn, nếu không có thì file tick đầu tiên.
* **Tuỳ chọn chỉ hiện khi dùng được:** đổi kiểu (Nối tiếp / Nhiều camera, Tăng tốc / Bỏ đoạn tĩnh, các chế độ Cắt, Sửa & lọc...) thì ô không liên quan được **ẩn hẳn** thay vì làm mờ. Chữ & logo chỉ hiện ô nhập khi tick mục tương ứng. Mô tả mỗi chức năng rút gọn một dòng, bấm **Chi tiết…** để đọc đủ.
* Các nút quản lý danh sách gom lại: **Xoá ▾** (dòng chọn / file đã tick / xoá hết), **Sắp xếp ▾**, **Tick ▾**.

## Có gì mới trong v1.5

* **Ghép nhiều camera nâng cấp:**
  * **Ghi tên ô** (*CAM 1, CAM 2…* hoặc tên file) và **Hiện giờ quay** trên từng ô, đồng hồ chạy theo video.
  * **Căn theo giờ quay:** dùng giờ trong tên file (`20261215_073121`) để các camera bắt đầu đúng thời điểm thật; camera bật muộn giữ khung đầu cho tới khi tới giờ, tất cả dùng chung một đồng hồ.
  * **Tiếng:** chọn tiếng của Camera 1–5 hoặc **Trộn tất cả camera**.
  * **Chuẩn hoá âm lượng** cho kết quả ghép.
* **Tab mới Chữ & logo:** chèn **giờ quay** (đọc từ tên file, chạy theo video), **chữ tuỳ ý** (có dấu tiếng Việt) và **logo** (chọn vị trí, cỡ, độ đậm).
* **Tab mới Che vùng:** khoanh bằng chuột các vùng cần che (biển số, khuôn mặt…) trên một khung hình rồi **Làm mờ**, **Mosaic** hoặc **Phủ đen** suốt cả video. Hợp với camera đặt cố định.
* **Sửa & lọc có thêm 2 kiểu:** **Làm sáng video tối** (Nhẹ/Vừa/Mạnh, kèm giảm hạt ở mức Vừa và Mạnh) và **Chống rung hình** (Nhẹ/Vừa/Mạnh).
* **Chuẩn hoá âm lượng** (về khoảng −16 LUFS) có ở tab **Âm thanh**, **Đổi video** và **Ghép video** (ghép nối tiếp: mỗi clip được đưa về cùng mức nên không còn đoạn to đoạn nhỏ). Không dùng được cùng *Đổi nhanh / Ghép nhanh* vì hai chế độ đó không nén lại.
* Chữ trên hình dùng phông **Segoe UI** của Windows. Muốn dùng phông khác, đặt file `font.ttf` cạnh app (hoặc thêm `--add-data "font.ttf;."` khi build).

## Có gì mới trong v1.4

* **Ghép nhiều camera không còn khung đen:** mỗi ô được lấp kín theo cách bạn chọn ở ô **Lấp ô / khung**: *Phủ kín (cắt mép)* (mặc định), *Nền mờ (thấy đủ hình)*, *Kéo giãn (có thể méo)* hoặc *Viền đen* (kiểu cũ).
* **Khung ra tự khớp camera:** ô **Khung ra** mặc định *Tự động*: khung được dựng theo tỉ lệ thật của các camera và số cột × hàng được chọn sao cho ô ít bị cắt nhất. Có thể ép *Ngang 16:9*, *Dọc 9:16* hoặc *Vuông 1:1*. Các ô luôn bằng nhau và khít nhau; hàng cuối thiếu camera thì các ô của hàng đó giãn ra cho kín.
* **Xem thử bố cục…:** dựng đúng một khung hình kết quả trước khi xuất, đổi tuỳ chọn rồi bấm *Làm mới* để so sánh.
* Kiểu **Nối tiếp** cũng dùng được ô *Lấp khung* (mặc định vẫn là *Viền đen*, giữ nguyên hình).
* **Nhanh hơn:** mỗi file chỉ đọc thông tin một lần (kết quả được nhớ lại), và thêm cả thư mục lớn được đọc 4 file cùng lúc.

## Có gì mới trong v1.3

* **Giao diện mới:** thanh chọn chức năng bên trái (nhóm *Chuyển đổi / Chỉnh sửa / Gửi đi*) thay cho hàng tab ngang; màu sáng phẳng, một màu nhấn xanh; danh sách trống có dòng hướng dẫn kéo thả; tuỳ chọn gom trong khung *Tuỳ chọn*.
* Vùng dưới gọn lại: dòng thư mục lưu, một dòng cài đặt (GPU, chất lượng, chạy cùng lúc, tiếng báo), thanh tiến độ và các nút. *Gửi tới* và *Giới thiệu* nằm trong nút **Thêm ▾**.
* Cửa sổ tự co theo màn hình nhỏ và tự căn giữa màn hình.

## Có gì mới trong v1.2

* **Sắp xếp danh sách** (nút *Sắp xếp ▾*): theo tên (số đúng thứ tự: 2 trước 10) hoặc theo giờ quay đọc từ tên file (`20261215_073121` hoặc `15122026_073121`); không đọc được thì lấy giờ sửa file. Nút **Thêm thư mục…** thêm cả thư mục video.
* Tab **Ghép video** có thêm kiểu **Nhiều camera trên 1 màn hình**: xếp 2–5 camera, bố cục *Lưới đều* hoặc *1 hình lớn + các hình nhỏ*, tuỳ chọn lấy tiếng từ camera 1.
* Tab mới **Sửa & lọc**: *Sửa file lỗi* (đóng gói lại nhanh, hoặc nén lại kỹ hơn) và *Khử nhiễu hình & tiếng* (Nhẹ/Vừa/Mạnh).
* **Chạy cùng lúc 1–2 file** (ô ở dòng GPU). Hiệu quả khi bật GPU; chỉ chạy CPU thì thường không nhanh hơn.
* Nút **Thêm vào menu Gửi tới**: bấm chuột phải file video trong Explorer → Gửi tới → Lò Video. Cũng mở được bằng cách chạy `Lò Video.exe đường_dẫn_file…`. App nhớ tab đang dùng lần trước.
* Thanh tiến độ giờ tính cho cả lô file.

## Có gì mới trong v1.1

* File xuất được ghi ra tên tạm `.part`, chỉ đổi tên khi xong; huỷ hoặc đóng app giữa chừng không để lại file dở.
* Bấm **Huỷ** có tác dụng ngay cả lúc app đang đọc thông tin file.
* **Cắt chính xác** được bật mặc định (cắt nhanh có thể lệch vài giây vì khung hình then chốt).
* Giao diện gọn hơn cho màn hình nhỏ (như 1366×768): nút Bắt đầu luôn hiện; chữ không bị mờ khi Windows phóng to.
* Tab mới **Rút gọn**: *Tăng tốc (timelapse)* và *Bỏ đoạn tĩnh* cho video camera cố định.
* **Mẫu có sẵn** ở tab Dọc ↔ Ngang (TikTok, YouTube, Facebook/Instagram) và Nén video (10 / 25 / 5 MB).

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

1. Tải ba file `lo_video.py`, `timeline.py` và `mpvplayer.py` (phải nằm cùng thư mục) và đặt `ffmpeg.exe` (nếu có) vào cùng một thư mục hoặc thêm FFmpeg vào `PATH`.
2. *(Tùy chọn)* Đặt file biểu tượng `icon.ico` vào cùng thư mục tài nguyên/app nếu muốn dùng icon riêng thay cho biểu tượng nút phát mặc định.
3. *(Tùy chọn)* Cài đặt `tkinterdnd2` để hỗ trợ kéo thả file:
```bash
pip install tkinterdnd2

```


4. Chạy ứng dụng:
```bash
python lo_video.py
```



### Cách 2: Đóng gói thành file `.exe` cho Windows bằng PyInstaller

Nếu muốn build thành một file `.exe` độc lập (ví dụ `Lò Video.exe`) kèm sẵn `ffmpeg.exe` và `icon.ico`:

1. Cài PyInstaller (và `tkinterdnd2` nếu dùng):
```bash
pip install pyinstaller tkinterdnd2

```


2. Đặt `lo_video.py`, `timeline.py`, `mpvplayer.py`, `ffmpeg.exe` và `icon.ico` (và `libmpv-2.dll` nếu muốn nhúng sẵn trình phát) vào cùng thư mục dự án, sau đó chạy lệnh build:
```bash
python -m PyInstaller --noconsole --onefile --name "Lò Video" --icon "icon.ico" --collect-all tkinterdnd2 --add-binary "ffmpeg.exe;." --add-data "icon.ico;." lo_video.py

```


> **Trình phát mpv (tuỳ chọn):** muốn nhúng sẵn vào exe, thêm `--add-binary "libmpv-2.dll;."` vào lệnh trên (cần có file `libmpv-2.dll` trong thư mục dự án). Hoặc không nhúng mà thả `libmpv-2.dll` cạnh file `.exe` sau khi build. Lấy file ở đâu: xem mục *Có gì mới trong v2.1*.
> 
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

### Chi tiết các tab chức năng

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
* **Kiểu Nhiều camera trên 1 màn hình** (xếp 2–5 camera): **Bố cục** *Lưới đều* hoặc *1 hình lớn + các hình nhỏ*; **Khung ra** *Tự động* / *Ngang* / *Dọc* / *Vuông*; **Lấp ô / khung**; **Tiếng** (không, Camera 1–5, hoặc trộn tất cả); **Ghi tên ô**; **Hiện giờ quay**; **Căn theo giờ quay**; **Chuẩn hoá âm lượng**; nút **Xem thử bố cục…**.
* **Ghép nhanh (các file phải cùng thông số)**: dùng `concat` demuxer với `-c copy` (chỉ áp dụng khi các file có cùng codec video, kích thước khung hình, fps và thông số âm thanh; nếu khác thông số sẽ báo lỗi để bạn bỏ tick).
* Khi **không** tick *Ghép nhanh*: chuẩn hóa kích thước, lấp khung theo ô *Lấp khung* (mặc định thêm viền đen nếu lệch tỉ lệ), đồng bộ fps và âm thanh stereo `48000 Hz` (tạo luồng âm thanh im lặng nếu video gốc không có tiếng), xuất file `*_ghep.mp4`.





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
* **Cắt chính xác (chậm hơn, mặc định bật)**: nếu bỏ tick, app cắt nhanh không nén lại nhưng điểm cắt có thể lệch vài giây; nếu tick, app nén lại H.264/AAC để cắt chuẩn xác hơn.





#### 7. Nén video (`zip`)

* **Công dụng**: nén video về dung lượng xấp xỉ mức MB mong muốn để tiện gửi qua Zalo, email.
* **Tùy chọn**:
* **Dung lượng mong muốn (MB)**: nhập số MB lớn hơn `0` (mặc định `25`). App tự tính bitrate video (dành `96 kbps` cho âm thanh nếu có, hệ số an toàn `0.92`) và tự hạ độ phân giải xuống `720p` hoặc `480p` nếu bitrate tính ra thấp để giảm vỡ hình. Xuất file `*_nen.mp4`.





#### 8. Rút gọn (`shrink`)

* **Công dụng**: rút ngắn video từ camera cố định. Video ra không có tiếng.
* **Tăng tốc (timelapse)**: chọn `2x` đến `60x`. Khung hình xuất tối đa 30 fps.
* **Bỏ đoạn tĩnh**: bỏ các khung hình gần như không đổi (`mpdecimate`). Chọn **Độ nhạy**: `Nhạy cao` giữ nhiều chuyển động nhỏ hơn, `Nhạy thấp` bỏ nhiều hơn. Chế độ này chưa hiện được phần trăm; xong sẽ ghi thời lượng còn lại ở cột Trạng thái.
* File ra: `*_x8.mp4` (tăng tốc) hoặc `*_chuyendong.mp4` (bỏ đoạn tĩnh).

---

### Cài đặt chung & Điều khiển ở cuối cửa sổ

* **Thư mục lưu…**: chọn thư mục xuất file. Nếu để trống, file xuất sẽ lưu cùng thư mục với file gốc. Mọi file xuất đều dùng quy tắc tự thêm hậu tố `_1`, `_2`… nếu trùng tên để không ghi đè file có sẵn.
* **Dùng card đồ họa (GPU)**: khởi động ứng dụng sẽ tự dò thử `NVIDIA` (`h264_nvenc`), `Intel` (`h264_qsv`), `AMD` (`h264_amf`). Khi thực thi nén H.264, app thử lần lượt các GPU khả dụng trước và luôn có **CPU** làm phương án dự phòng cuối cùng.
* **Chất lượng**: `Nhỏ gọn`, `Cân bằng` (mặc định), `Cao (chậm hơn)` — áp dụng cho các tác vụ nén lại (đổi video, ghép, cắt chính xác, dọc ↔ ngang, âm thanh).
* **Phát tiếng báo khi xong**: bật/tắt âm báo khi hoàn tất hoặc lỗi.
* **▶ Bắt đầu / Huỷ / Mở thư mục / Giới thiệu**: chạy tác vụ, dừng tiến trình FFmpeg đang chạy, mở nhanh thư mục chứa file vừa xuất (trên Windows) và xem thông tin phiên bản.

#### 12. Timeline (`edit`)

* Tab chỉ có nút **Mở trình chỉnh sửa timeline…**; toàn bộ thao tác nằm trong cửa sổ chỉnh sửa (xem mục *Có gì mới trong v2.0*). Nút **▶ Bắt đầu** ở tab này cũng chỉ mở cửa sổ chỉnh sửa; việc xuất bắt đầu bằng nút **Xuất video…** trong cửa sổ đó.
* Phím tắt: `S` chia · `Q` / `W` cắt đầu / đuôi tới đầu đọc · `Del` xoá · `Ctrl+Z` / `Ctrl+Y` hoàn tác / làm lại · `Ctrl+S` lưu dự án · `←` `→` nhích đầu đọc · `Home` / `End` về đầu / cuối · `+` `-` thu phóng.

#### 9. Sửa & lọc (`fix`)

* **Sửa file lỗi**: đóng gói lại nhanh, hoặc nén lại kỹ hơn.
* **Khử nhiễu hình & tiếng**: mức Không/Nhẹ/Vừa/Mạnh cho hình và cho tiếng.
* **Làm sáng video tối**: chỉnh sáng, tương phản, gamma; mức Vừa và Mạnh kèm giảm hạt. Xuất `*_sang.mp4`.
* **Chống rung hình**: làm êm hình quay cầm tay (Nhẹ/Vừa/Mạnh). Xuất `*_chongrung.mp4`.

#### 10. Chữ & logo (`mark`)

* **Hiện giờ quay**: đọc từ tên file (không có thì dùng giờ sửa file trừ đi thời lượng); đồng hồ chạy theo video. Chọn vị trí và dạng *Ngày và giờ* / *Chỉ giờ*.
* **Chèn chữ**: chữ tuỳ ý, có nền đen mờ cho dễ đọc.
* **Chèn logo**: chọn ảnh (png/jpg…), vị trí, cỡ (5–30% bề ngang) và độ đậm. Xuất `*_chu.mp4`.

#### 11. Che vùng (`mask`)

* Bấm **Chọn vùng che…**, kéo chuột để khoanh một hoặc nhiều vùng, kéo thanh trượt để chọn khung hình thấy rõ vùng cần che.
* **Kiểu che**: *Làm mờ*, *Mosaic (ô vuông)*, *Phủ đen*. Vùng được che suốt cả video; các file trong danh sách dùng chung các vùng đã khoanh. Xuất `*_che.mp4`.
