# KẺ SĂN ALIEN – Bản Contra (cuộn ngang)

Đề tài 22 – Nhóm game Khoa học viễn tưởng.
Công nghệ thị giác máy tính: **Hand Tracking** (MediaPipe) + **Object Detection** (YOLOv8n).
Độ khó: 4/5.

## V4.1 · Tiếng gõ thứ tư

**Vào thẳng bằng một hoặc hai tay.** Sau khi cài đặt, mở `chay_game_cu_chi.bat` trong thư mục KeSanAlien. Tệp này chạy `chay_game.bat --hands` cho lượt hiện tại. Có thể chạy `python ke_san_alien_contra.py --hands` trong môi trường đã cài thư viện. Khi webcam hoạt động, bạn có thể điều khiển từ sảnh đến lúc thoát mà không dùng phím hoặc chuột. **Chờ người dùng thử webcam thật.** Xem [hướng dẫn và bảng cử chỉ](README_WEBCAM.md).

Ben hứa đưa Linh, Minh và An về nhà. Ba khoang đông lạnh, mỗi người gõ một tiếng nếu còn tỉnh. Vậy ai gõ tiếng thứ tư? Tàu cứu hộ đang đến gần trạm Orion-9. Hãy lần theo giọng nói trên loa trước khi họ cập bến.

- Nếu dùng chuột hoặc bàn phím, tại sảnh chọn **Chiến dịch mới** hoặc **Bắt đầu chiến dịch** để xem mở đầu. Dùng ← / → và Enter hoặc nhấp để gõ đáp lại, nghe thêm hoặc bỏ qua. Backspace quay về sảnh trước khi xác nhận. Nếu đã có điểm lưu, chọn **Tiếp tục từ điểm lưu** để giữ lượt đang chơi. Khi xác nhận lượt mới, bản trước được giữ trong `save_v41.previous.json`.
- Khi đến gần từng khoang, game dừng để bạn quyết định. Nếu đã hẹn quay lại, dùng E hoặc chụm tay phải khi đứng gần. Linh nối điện dự phòng, Minh có một liều hồi máu, An chặn một lần gọi lính. Có thể quay lại trước khi vào tổ.
- Enter chuyển lời bộ đàm. Tab mở nhật ký khi đang di chuyển. Dùng ← / → để lật trang. Khi đang chọn câu trả lời hãy bấm **Xem nhật ký**. Tab ở màn mở đầu, bảng điện hoặc tín hiệu cuối sẽ bỏ qua bước đó.

Sau khi mở khoang 01, bảo vệ Linh trong chín giây. Hạ quái mang dấu đỏ hoặc đứng sát Linh và giữ đỡ. Quái tới từ cả hai phía. Khi Linh hết máu, thử lại từ mốc mở khoang. Trong lúc tạm dừng, chọn **Về mốc gần nhất** để quay về. Tên mốc hiện ở sảnh.

## Hai tuyến tín hiệu và ba ký ức

1. **Khôi phục hộp đen** ở khoang đáp. Theo mũi tên qua ba trạm, kể cả khi phải quay lại. Ở trong vòng cho đầy tiến độ và hạ hết lính đánh dấu. Cứu Linh hoặc có đèn quét giúp nạp nhanh hơn. Trạm cuối trước oxy mở ký ức **Đèn ngoài hành lang**. Lời thoại đổi theo việc cứu Linh và đáp đèn cho An.
2. **Phá tín hiệu mồi** trong phòng thí nghiệm. Đi qua ba trạm tiếp theo. Đỡ hoặc nhảy đúng lúc sóng giả tới để được cộng tiến độ. Qua khu khoang An, ký ức **Một hơi thở** nối tiếng ho của Minh với lệnh cập bến.
3. Hạ Hoàng hậu để xem **Lời hứa trên kính**. Chỉ người đã cứu bước ra khỏi khoang. Quyết định có gọi tàu sau đoạn này.

Mỗi ký ức có bốn nhịp, tự chuyển sau 14 giây. Giơ OK sau nửa giây đầu để bỏ qua. Mở nhật ký để đọc lại những câu đã ghi.

## Điều khiển và cân bằng

Từ sảnh hoặc khi tạm dừng bằng Esc, chọn **Cài đặt**. Chọn chuột kèm bàn phím, chỉ bàn phím hoặc cử chỉ qua webcam. Nút C yêu cầu nhận lại hai tay. Chọn thiết bị từ 0 tới 3 và bật hoặc ẩn khung xem trước. Nếu camera không mở được, bạn có thể tiếp tục bằng chuột và bàn phím. Nút cử chỉ cho phép thử kết nối lại. Khi chạy bằng chay_game_chuot.bat, game luôn khởi động bằng chuột và phím. Dùng chay_game.bat để sử dụng lựa chọn đã lưu.

Khung vàng đánh dấu kẻ địch gần nhất trong tầm mà bạn nhìn thấy. Tự ngắm bật mặc định. Nhấn J hoặc dùng cử chỉ bắn để ra đòn. Tắt tự ngắm để chọn hướng thủ công. Tầm bắn chính theo mét trong game là Ben 34, Swampfire 30, Humungousaur 26, Big Chill 32, Feedback 29, Way Big 38 và Alien X 36. Ba mức Dễ, Thường và Khó lần lượt nhận 70%, 100% và 135% sát thương chiến đấu. Các mối nguy môi trường giữ nguyên.

**Thử trùm** gọi Hoàng hậu làm mục tiêu trong phòng tập. Dùng **Quái đánh** hoặc **Thử động tác** để xem đòn. Trong chương 3, Hoàng hậu tự chiến đấu và đổi pha khi còn nửa máu. Dùng bảng gây nhiễu gần cửa tổ để mở giáp trong 3,5 giây.

Mở đầu hỗ trợ bốn bản thu tùy chọn. Có thể thu thêm giọng giả và các trang thoại chiến dịch. Xem [lời thoại và hướng dẫn thu](assets/voice/intro/THU_GIONG.md).

## Phòng luyện tập

Chọn **Phòng luyện tập** trong sảnh. Bấm **0** để trở về Ben hoặc **1–6** để đổi trực tiếp giữa sáu dạng alien. Bạn cũng có thể bấm thẻ nhân vật. Mỗi dạng không giới hạn thời gian trong phòng tập. Khi dùng webcam, giơ chữ L tay trái để mở vòng chọn. Hi trái mở bảng tập, ngón cái xuống đóng bảng.

Bấm năm thẻ chiêu phía dưới hoặc dùng J, K, L, U, Shift. Theo dõi thời gian hồi trên từng thẻ trước khi dùng lại. Dùng A/D để áp sát khi thử đòn cận chiến. Big Chill bay bằng W/S. Feedback có sẵn điện cho mỗi lần thử chiêu đặc biệt. Năm vạch dưới mỗi dạng ghi lại các chiêu đã dùng trong buổi tập.

**Đổi quái** chuyển qua năm loại mục tiêu. **Quái đánh** giúp thử phòng thủ. **Thử động tác** mở các nút chạy, nhảy, trúng đòn và đòn riêng của Hoàng hậu. **Tốc độ** đổi giữa 1×, 0,5× và 0,25×. **Đặt lại** giữ dạng, mục tiêu và các chiêu đã thử. Về sảnh để kết thúc buổi tập. Không có điểm hay phần thưởng chiến dịch trong phòng tập.

## 1. Yêu cầu
- Python **3.10 hoặc 3.11** (khuyên dùng; 3.12 có thể chạy nhưng ít được thử).
- Webcam (nếu không có, dùng chế độ chuột/bàn phím).
- Máy có CPU từ trung bình trở lên; YOLO chạy ổn hơn nếu có GPU.

## 2. Cài đặt
**Windows:** nhấp đúp `cai_dat.bat`.
**macOS / Linux:** `chmod +x *.sh && ./cai_dat.sh`.
Chỉ muốn thử không webcam: `pip install -r requirements_chuot.txt`.

## 3. Chạy game
| Muốn | Windows | macOS / Linux |
|---|---|---|
| Chơi bằng hai tay | `chay_game_cu_chi.bat` | `python ke_san_alien_contra.py --hands` |
| Dùng lựa chọn đã lưu | `chay_game.bat` | `./chay_game.sh` |
| Webcam + nhận diện vật thể | Chạy `cai_dat_yolo.bat` một lần, rồi `chay_game_yolo.bat` | Cài thêm `pip install -r requirements_yolo.txt`, rồi `./chay_game.sh --yolo` |

Khi ObjectDetect đang bật, đưa một **điện thoại** vào khung hình để hồi 25 HP
(nếu còn thiếu máu; tối đa một lần mỗi 8 giây), hoặc đưa **chai nước** vào để
nạp mặt nạ oxy. Các lớp phổ thông do YOLO COCO nhận diện là `cell phone` và
`bottle`; camera cần nhìn rõ vật thể. Trong chiến đấu, giơ **ngón cái phải**
để lướt; mỗi dạng có màu/vệt lướt riêng.
| Chuột + bàn phím | `chay_game_chuot.bat` | `./chay_game.sh --mouse` |

Lần đầu bật `--yolo`, máy tự tải `yolov8n.pt` (cần internet). Không mở được webcam thì game tự chuyển sang chế độ chuột/bàn phím.
Đổi webcam: thêm `--cam 1`.

## 4. Điều khiển hai tay

Giữ cả hai bàn tay trong khung hình và tách rời. Một lần trỏ chuyển một mục. Thả lỏng giữa hai lệnh, nhất là sau khi giơ OK. Hi là tư thế chào tay giữ khoảng 0,6 giây.

| Khi chơi | Cách dùng tay |
|---|---|
| Sảnh, cài đặt và lựa chọn | Giơ ngón trỏ tay trái để về mục trước, tay phải để sang mục sau. Giơ OK để chọn, ngón cái xuống để hủy hoặc quay lại. Cái lên cuộn lên, Rock cuộn xuống. Ở sảnh, Hi phải mở cách chơi và chữ L phải mở cài đặt. |
| Vào chiến dịch | Chọn **Tiếp tục từ điểm lưu** để giữ lượt đang chơi hoặc bắt đầu lượt mới. Trỏ để chọn gõ đáp lại, nghe thêm hoặc bỏ qua rồi giơ OK. |
| Di chuyển | Nắm tay trái để lấy tâm, kéo ngang để đi, kéo lên để nhảy. Đưa về tâm trước khi nhảy tiếp. Mở tay để dừng. Big Chill bay theo trục dọc. |
| Năm chiêu tay phải | Tạo hình súng để bắn, nắm để đấm, xòe để đỡ, Rock để dùng chiêu đặc biệt, ngón cái lên hoặc búng để lướt. |
| Biến hình | Khi Ben đủ năng lượng hoặc trong phòng tập, giơ **chữ L tay trái** để mở vòng. Trỏ trái/phải để duyệt cả sáu dạng, gồm Alien X. Giơ OK chọn dạng đang sáng, hạ ngón cái để hủy. |
| Tương tác | Đứng gần khoang, đèn, oxy, cửa hoặc bảng điều khiển. Chụm tay phải và giữ đến khi phản hồi hoàn tất. Khi có lựa chọn, nhả tay rồi trỏ và giơ OK. |
| Bảo vệ Linh | Trong chín giây nối điện, đứng sát Linh, xòe tay để đỡ hoặc bắn hạ quái có dấu đỏ. Xòe tay trái trong vùng bảo vệ để có thể đồng thời bắn tay phải. |
| Nhật ký | Giơ **Hi trái** khi đi hoặc khi đọc thoại. Cái lên xem trang cũ hơn, Rock xem trang mới hơn. Cái xuống đóng nhật ký. |
| Phòng luyện tập | **Hi trái** mở bảng tập. Trỏ và OK để đổi quái, thử trùm, đổi dạng, chọn Ben, thử động tác hoặc về sảnh. Cái xuống đóng bảng để tiếp tục tập. Phòng tập tách khỏi tiến độ chiến dịch. |
| Tạm dừng và hồi sinh | Trong trận, hạ ngón cái phải. Trỏ tới tiếp tục, cài đặt, về mốc hoặc về sảnh rồi OK. Khi thua, chọn thử lại từ mốc nếu có. |
| Kết thúc và thoát | Sau trận trùm, chọn gọi tàu hoặc giữ im lặng. Ở màn kết quả, trỏ và OK để chơi lại hoặc trở về sảnh. Tại sảnh, chọn **Thoát game** rồi giơ OK. |

Xem [bảng cử chỉ đầy đủ](BANG_CU_CHI.md). Bàn phím hỗ trợ G để ẩn hoặc hiện gợi ý, H để thu gọn lời suy nghĩ và C để căn lại tay.

**YOLO tùy chọn** dùng chai hoặc cốc cho mặt nạ oxy, sách hoặc điều khiển từ xa cho thẻ từ, điện thoại cho Alien X. Chạy bằng cờ --yolo.

**Chuột/bàn phím (`--mouse`):** `A/D` chạy, `W`/`SPACE` nhảy, `S` xuống, chuột ngắm, chuột trái bắn, `F` đấm, `X` phòng thủ, `R` đặc biệt, `Q` lướt, `E` cứu người, `1–5` chọn dạng, `6` Alien X, `O/B/F8` giả lập chai/sách/điện thoại, `ESC` tạm dừng.

## 5. Chiêu của từng dạng
| Dạng | Bắn (GUN) | Đấm (FIST) | Tay mở (OPEN) | Rock (R) | Cái lên hoặc búng (Q) |
|---|---|---|---|---|---|
| Ben (người) | Súng blaster | Đấm | Khiên | Radar lộ Alien ẩn | Lướt né |
| Swampfire | Cầu lửa | Đấm lửa | Tái sinh hồi máu | Roi dây leo | Sóng lửa |
| Humungousaur | Ném đá | Đấm nghiền | Giáp dày | Cuồng nộ | Húc tới |
| Big Chill | Mảnh băng | Vuốt băng | Xuyên vật thể | Hơi thở băng | Lao bay |
| Feedback | Tia điện lan | Đấm điện | Hấp thụ đạn | Xả điện | Giật lao tới |
| Way Big | Tia vũ trụ | Giậm chân | Tường vũ trụ | Nổ vũ trụ | Quét tay |
| Alien X | Đạn thực tại | Đấm thực tại | Bất khả xâm phạm | Ngưng đọng thời gian | Dịch chuyển |

Mỗi dạng có hoạt ảnh biến hình riêng và thời lượng giới hạn 20–26 giây trong chiến dịch.

## 6. Cấu trúc thư mục
```
KeSanAlien/
├── ke_san_alien_contra.py   # game + MediaPipe + YOLO + điều khiển
├── requirements.txt         # đầy đủ (webcam + YOLO)
├── kiem_tra_webcam.py       # công cụ kiểm tra 2 tay/cử chỉ/YOLO
├── requirements_chuot.txt   # tối thiểu (chuột/bàn phím)
├── cai_dat.bat / .sh        # tạo môi trường ảo + cài thư viện
├── chay_game*.bat / .sh     # chạy game
├── build_exe.bat            # đóng gói .exe (chưa kiểm thử)
└── tests/                   # kiểm thử cử chỉ và từng dạng biến hình
```
Bản webcam V4.1 dùng **gesture_kit.py** và **v41_input.py** với cấu hình **gesture-bindings.json**. Các phần còn lại gồm `classify_static` / `count_fingers` / `SwipeDetector` (nhận dạng cử chỉ), `CameraInput` (MediaPipe + YOLO, chạy luồng riêng), `Game` (logic), `FORMS` / `PRIMARY` / `MELEE` (cân bằng chỉ số các dạng).

Kiểm thử không cần webcam: `python tests/test_forms.py` rồi `python tests/test_contra.py` (chạy được ở chế độ không màn hình).

## 7. Khắc phục sự cố
- **Không mở được webcam/MediaPipe:** game hiển thị thông báo và tự chuyển sang chuột/bàn phím; kiểm tra quyền Camera, đóng ứng dụng đang dùng webcam, thử `--cam 1` và đảm bảo `mediapipe==0.10.14` đã cài trong đúng môi trường Python.
- **Nhận nhầm cử chỉ:** đặt camera ngang tầm mắt, cách khoảng 60–80 cm, đủ sáng và để hai tay tách nhau. Có debounce vài frame để chống rung.
- **Webcam bị ngắt giữa trận:** game tự chuyển sang chuột/bàn phím và hiện thông báo.
- **Kiểm tra cử chỉ độc lập:** chạy `python kiem_tra_webcam.py`; dùng `--cam 1` nếu cần đổi camera.
- **FPS thấp:** tắt `--yolo`; YOLO đã chạy thưa (mỗi 5 khung), có thể tăng thành 8.
- **YOLO không nhận chai/sách:** đưa vật gần hơn, nền đơn giản, đủ sáng.

## 8. Đối chiếu yêu cầu đề tài
Cốt truyện 3 chương · chiến đấu/combo bằng cử chỉ · nhiều loại Alien + Boss 2 pha · AI theo trạng thái (tuần tra → đuổi → tấn công) · 10 tư thế, 2 hành động, 3 cử chỉ tương tác vật thể · Object Detection làm nhiệm vụ.
**Còn thiếu để đủ đồ án thật:** thu dataset tự thu và huấn luyện model thay cho luật hình học; fine-tune YOLO cho vật thể riêng (thẻ từ…); đo Accuracy/Macro-F1/FPS/độ trễ; khảo sát người chơi.

## 9. Tài nguyên

Bản V4.1 dùng gói đồ họa trong assets/alien_v4. Thư mục assets/characters giữ các hình từ bản cũ để tương thích. Các tài nguyên do chủ dự án cung cấp cần được kiểm tra quyền sử dụng trước khi phát hành công khai.
