# TƯƠNG TÁC CHỐT — KẺ SĂN ALIEN V4.1

Tài liệu này là bảng chuẩn để giao diện, âm thanh và bộ gán cử chỉ dùng cùng một tên hành động. Tất cả hành động vẫn có thể thực hiện bằng chuột và bàn phím khi camera tắt.

| Mã | Ngữ cảnh | Hành động người chơi | Phản hồi nhìn bắt buộc | Trạng thái thành công / thất bại | Cử chỉ gợi ý |
|---|---|---|---|---|---|
| rescue_linh | Thám hiểm | Mở khoang 01 và cứu Linh | Đèn khoang đổi màu, sóng năng lượng, bong bóng suy nghĩ cạnh Linh | Thành công khi khoang mở. Nếu chưa đúng vị trí, giữ nguyên nhắc tại khoang | Chụm tay phải |
| guard_linh | Bảo vệ | Đứng trong vùng che chắn hoặc hạ quái đang nhắm Linh | Vòng vùng bảo vệ, mũi tên hướng quái, thanh máu Linh, thanh tiến độ nối nguồn | Thành công khi đủ 9 giây. Thất bại khi máu Linh về 0 | Xòe tay trái để chắn, tay phải bắn |
| rescue_crew | Thám hiểm | Cứu Minh hoặc An | Đèn khoang, nhãn tên, hiệu ứng mở khóa và mốc lưu | Thành công khi đồng đội theo sau. Không lặp lại quái/vật phẩm đã xử lý | Chụm tay phải |
| answer_lamp | Cốt truyện | Đáp đèn tại trạm tín hiệu | Nhịp đèn, vòng lan theo hướng, trạng thái đã đáp | Thành công khi tín hiệu được xác nhận | Chụm tay phải hoặc Hi phải |
| take_oxygen | Thám hiểm | Nạp oxy trước vùng khí độc | Vòng tiến độ nhỏ trên trạm, thanh O2 tăng, cảnh báo đổi trạng thái | Thành công khi O2 được nạp. Thất bại khi rời trạm quá sớm | Chụm tay phải hoặc nhặt |
| choose_power | Thám hiểm | Chọn quạt lọc hoặc đèn quét | Lựa chọn ở cạnh dưới, panel đổi màu và hiệu ứng đường gió / radar | Thành công khi một nguồn được xác nhận | Ngón trỏ rồi OK |
| open_gate | Thám hiểm | Mở cửa an ninh | Thanh giữ tại cửa, đèn đỏ sang xanh, cửa nâng lên | Thành công khi giữ đủ thời gian. Hủy khi rời vùng hoặc bị hạ | Chụm tay phải hoặc xòe rồi bóp |
| jam_boss | Boss | Kích hoạt bảng gây nhiễu | Vòng nhiễu, chữ GIÁP HỞ, thanh hồi chiêu và đèn panel | Thành công khi giáp Hoàng hậu mở trong cửa sổ sát thương | Chụm tay phải hoặc xòe rồi bóp |
| transform | Chiến đấu | Chọn dạng Alien | Chuyển cảnh ngắn, tia sáng theo màu dạng, tên dạng và thanh tiến trình | Thành công khi dạng mới hoạt động. Hủy khi chọn ô khóa | L trái, trỏ trái/phải rồi OK |
| use_skill | Chiến đấu | Bắn, đánh, chắn, đặc biệt, lướt | Biểu tượng kỹ năng sáng, hồi chiêu, hit-confirm hoặc miss rõ | Thành công khi đòn chạm mục tiêu. Block, miss và bất tử phải khác nhau | Tay súng, nắm, xòe, Rock, cái lên hoặc búng |
| checkpoint | Tạm dừng / thám hiểm | Về mốc gần nhất hoặc tiếp tục từ mốc | Hạt sáng tại mốc, nhãn tên mốc, thông báo Đã lưu ngắn | Thành công khi hồi đúng mốc và giữ trạng thái đã xử lý | Ngón cái xuống mở tạm dừng, trỏ đến mốc rồi OK |
| pause | Tạm dừng | Mở tạm dừng, cài đặt hoặc nhật ký | Màn phủ tối, focus rõ, không tiếp tục mô phỏng khi dừng | Thành công khi chọn mục. Hủy bằng Esc hoặc ngón cái xuống | Ngón cái xuống |
| boss_finisher | Boss | Hạ Hoàng hậu, ưu tiên lúc giáp hở | Chớp giới hạn, VFX riêng, rung có thể giảm, màn thắng sau xác nhận | Thành công khi boss về 0 máu. Không suy ra trúng đòn chỉ từ VFX | Dùng đòn gây sát thương |

## Điều khiển từ sảnh đến cuối chiến dịch

**Vào thẳng bằng cử chỉ.** Sau khi cài đặt, mở `chay_game_cu_chi.bat` trong thư mục KeSanAlien. Tệp này chạy `chay_game.bat --hands` cho lượt hiện tại. Có thể chạy `python ke_san_alien_contra.py --hands` trong môi trường đã cài thư viện. Khi webcam hoạt động, bạn có thể điều khiển từ sảnh đến lúc thoát mà không dùng phím hoặc chuột. **Chờ người dùng thử webcam thật.**

Bảng dưới đây mô tả cấu hình hai tay. Khi dùng một tay, xem BANG_CU_CHI.md để chọn động tác tương ứng. Trong chế độ hai tay, giữ hai bàn tay tách rời và trong khung hình. Một lần trỏ chuyển một mục. Thả lỏng giữa hai lệnh, nhất là sau khi giơ OK. Hi là tư thế chào tay giữ khoảng 0,6 giây.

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
| Kết thúc và thoát | Sau trận trùm, đi về phía kênh cứu hộ bên phải, giữ tương tác 0,55 giây rồi chọn gọi tàu hoặc giữ im lặng. Ở màn kết quả, trỏ và OK để chơi lại hoặc trở về sảnh. Tại sảnh, chọn **Thoát game** rồi giơ OK. |

## Hai tuyến tín hiệu và ba ký ức

1. **Khôi phục hộp đen** ở khoang đáp. Theo mũi tên qua ba trạm, kể cả khi phải quay lại. Ở trong vòng cho đầy tiến độ và hạ hết lính đánh dấu. Cứu Linh hoặc có đèn quét giúp nạp nhanh hơn. Trạm cuối trước oxy mở ký ức **Đèn ngoài hành lang**. Lời thoại đổi theo việc cứu Linh và đáp đèn cho An.
2. **Phá tín hiệu mồi** trong phòng thí nghiệm. Đi qua ba trạm tiếp theo. Đỡ hoặc nhảy đúng lúc sóng giả tới để được cộng tiến độ. Qua khu khoang An, ký ức **Một hơi thở** nối tiếng ho của Minh với lệnh cập bến.
3. Hạ Hoàng hậu để xem **Lời hứa trên kính**. Chỉ người đã cứu bước ra khỏi khoang. Quyết định có gọi tàu sau đoạn này.

Mỗi ký ức có bốn nhịp, tự chuyển sau 14 giây. Giơ OK sau nửa giây đầu để bỏ qua. Mở nhật ký để đọc lại những câu đã ghi.

| Mã | Ngữ cảnh | Cách điều khiển và phản hồi |
|---|---|---|
| open_journal | Chiến dịch | Hi trái mở nhật ký, lật trang bằng ngón cái lên hoặc Rock, đóng bằng cái xuống. |
| hands_practice | Phòng tập | Hi trái mở bảng tập, viền vàng đánh dấu mục được chọn. Cái xuống trở lại tập. |
| relay_0 / relay_1 | Thám hiểm | Mỗi tuyến ba trạm. Vòng tiến độ đầy và hết lính đánh dấu mới hoàn tất. |
| memory_0 / memory_1 / memory_2 | Chuyển cảnh | Bốn nhịp, OK bỏ qua. Nội dung ghi lại trong nhật ký. |
| result_retry / result_lobby | Kết quả | Trỏ tới nút, OK thử lại hoặc trở về sảnh. |
| quit_game | Sảnh webcam | Chọn Thoát game và xác nhận bằng OK. |

## Cổng chuyển vùng

Mỗi ký ức kết thúc bằng một dải thông báo tên chương và điểm đến. Vòng cung trắng trên cổng đầy sau **0,55 giây** giữ tương tác. Khi dùng bàn phím, giữ **E**. Với cấu hình cử chỉ mặc định, chụm tay. Nếu nhả giữa chừng, vòng trở về đầu. Tùy chọn giảm chớp giữ lại chữ, vòng tiến độ và màu cổng.

| Vị trí | Cách đi tiếp | Cách quay lại |
|---|---|---|
| Khoang đáp, cổng xanh | Nạp oxy. Nhả tay rồi giữ lại để mở cổng. Nhảy qua khe đến bảng điện. Nếu trượt, mốc oxy vẫn giữ cổng đã mở. | Khi chưa cứu Linh, chọn cổng có mũi tên trái ở sau bảng điện để quay về khoang của cô. |
| Phòng thí nghiệm, cổng vàng | Đứng trước khoang An nếu muốn cứu cô. Đi sang phải đến cổng để vào tổ. | Khi thiếu người, cổng bên trái trước khi vào trận Hoàng hậu đưa bạn về khoang chưa cứu. Mốc xa nhất vẫn còn. |
| Tổ Hoàng hậu, cổng tím | Sau ký ức, đi đến máy phát bên phải. Giữ tương tác để mở lựa chọn. Nhả tay trước khi chọn gọi tàu hoặc giữ im lặng. | Khi đã vào trận, đường quay lại đóng. |

## Quy tắc trình bày

- Nhắc tương tác nằm gần vật thể hoặc nhân vật liên quan. Không đặt hộp thoại giữa màn hình trong lúc chiến đấu.
- Một thao tác có cả tín hiệu nhìn và tín hiệu nghe. Khi tắt âm thanh, vòng tiến độ, màu và chữ vẫn phải đủ để hiểu.
- Cảnh bảo vệ Linh tách rõ ba thông tin là thời gian còn lại, máu Linh và vị trí vùng che chắn.
- Cảnh Boss tách rõ cảnh báo đòn lao, giáp đang bật và giáp đang hở.
- Chớp màn hình, rung camera và hiệu ứng sáng có thể giảm hoặc tắt trong cài đặt. Không để hiệu ứng che mục tiêu hay thanh máu.
- Kết quả của hành động do trạng thái game quyết định. Hiệu ứng chỉ trình bày kết quả đã xác nhận.

## Giới hạn kiểm tra

- Các kiểm thử tự động dùng màn hình Pygame giả lập và dữ liệu trạng thái, chưa thay thế thử nghiệm webcam thật.
- Âm thanh vật lý và loa/tai nghe thật cần người dùng nghe thử. Tài liệu này chỉ chốt thời điểm phát và tín hiệu nhìn đi kèm.
