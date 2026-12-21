# Thu lời thoại cho Tiếng gõ thứ tư

Thu từng câu thành một tệp WAV PCM 16 bit, mono, 44.100 Hz. Đặt các tệp cạnh tài liệu này, rồi mở lại game và chọn **Chiến dịch mới**. Game tự phát giọng ở đầu mỗi câu, giảm nhạc nền và giữ phụ đề. Các tiếng gõ được tạo riêng, không cần thu kèm.

| Tệp | Bắt đầu | Độ dài gợi ý | Lời thoại |
| --- | --- | --- | --- |
| 01_ben.wav | 0 giây | 2,6 giây | Ai còn tỉnh, gõ lên kính một lần nhé. |
| 02_ben.wav | 2,85 giây | 3 giây | Ba người… Vậy ai vừa gõ tiếng thứ tư? |
| 03_ship.wav | 6,10 giây | 3,6 giây | Ben, chúng tôi vừa nhận được lệnh cập bến của cậu. |
| 04_ben.wav | 9,95 giây | 4 giây | Tôi chưa ra lệnh! Giữ khoảng cách. Tôi sẽ đưa cả ba về. |

Ben nói nhẹ lúc gọi người trong khoang, khựng lại sau “Ba người”, rồi dứt khoát khi ngăn tàu cập bến. Người trên tàu cứu hộ đọc rõ, bình tĩnh như đang xác nhận lệnh qua bộ đàm.

Cắt bớt khoảng lặng đầu câu và giữ âm lượng các câu tương đương nhau. Giọng mới sẽ ngắt câu trước. Chọn một phản hồi hoặc quay về sảnh sẽ dừng lời đang phát. Bạn có thể thêm lần lượt từng bản thu. Khi tệp thiếu hoặc không đọc được, phụ đề và nhịp đèn vẫn hoạt động.

## Giọng sao chép trước tổ

Tệp tùy chọn **05_fake_ben.wav** đặt cạnh bốn bản thu trên. Đọc “An toàn rồi. Cứ cập bến.” trong khoảng hai giây, bình tĩnh như đang mời tàu vào. Game xử lý độ vang khi phát sự kiện fake_ben_signal ở trang transmitter. Thu giọng khô, giữ nguyên bản gốc. Khi thiếu giọng thật, hiệu ứng tín hiệu giả và phụ đề vẫn truyền đạt manh mối.

## Thoại trong hành trình

Các tệp tùy chọn bên dưới đặt cùng thư mục này. Một tệp cho mỗi trang. Khi thu, bỏ tên người nói và phần mô tả hành động. Cảnh có hai người dùng một tệp ghép sẵn, đọc theo thứ tự. Thời lượng gợi ý dưới đây chừa thời gian chuyển trang. Quyết định tiếp theo có thể ngắt lời.

| Tệp | Tối đa gợi ý | Lời trên màn hình |
|---|---|---|
| story_reply.wav | 3,6 giây | Cốc, cốc. Loa nhại lại cả hai tiếng. / Giọng thì thầm — Im đi! Nó đang học. |
| story_listen.wav | 3,6 giây | Đèn thứ tư lóe lên. Lại tiếng ho ấy. / Cả chỗ ngắt hơi cũng giống hệt… |
| story_dock.wav | 3,6 giây | Cửa sau khóa rồi. Mình phải đi tiếp. / Theo đèn sàn đến khoang 01. |
| story_linh.wav | 3,6 giây | Linh — Ben, nhìn hai bên cửa! / Che cho tôi. Chỉ chín giây thôi. |
| story_breaker.wav | 3,6 giây | Linh — Hồi bé, cứ tối là An gõ vách. / Tôi nháy đèn. Nó mới chịu ngủ. |
| story_lamp.wav | 3,6 giây | An — Chị Linh? Em thấy đèn rồi! / Đến nửa máu, giáp nó hở bốn giây. |
| story_both.wav | 2,5 giây | Linh — Nghe quạt chạy chưa? Đèn cũng sáng rồi. |
| story_fan.wav | 2,5 giây | Gió mát rồi. Mình có thêm thời gian thở. |
| story_default_fan.wav | 2,5 giây | Quạt lọc tự bật. Khí độc đang loãng dần. |
| story_scan.wav | 2,5 giây | Đèn vừa quét qua… Có thứ đang ẩn nấp! |
| story_reply_clue.wav | 3,6 giây | Loa — Cốc, cốc. Cứu tôi với! / Nó ghép tiếng gõ của mình vào lời cầu cứu. |
| story_listen_clue.wav | 3,6 giây | Lại tiếng ho. Đúng đoạn mình đã thu. / Lần này nó ghép thêm lệnh cập bến. |
| story_skip_clue.wav | 3,6 giây | Cứ sau ba tiếng gõ trên kính… / Loa lại phát lệnh cập bến bằng giọng mình. |
| story_wave.wav | 3,6 giây | Hai bản ghi trùng khít. / Có thứ đang nhử tàu cứu hộ đến đây. |
| story_minh.wav | 3,6 giây | Minh — Tay cậu còn run hơn tay tôi. / Còn một liều thôi. Tôi để dành cho cậu. |
| story_checked.wav | 3,6 giây | Bản ghi lặp đúng từng nhịp thở. / Sáu giây nữa là mất dấu phục kích! |
| story_direct.wav | 3,6 giây | Mình mở cửa mà chưa quét… / Phải để mắt đến cả hai bên. |
| story_an.wav | 3,6 giây | An — Chị Linh đâu rồi? / Em gõ mãi mà chẳng thấy chị đâu. |
| story_sisters.wav | 3,6 giây | An — Sao chị lâu thế? / Linh — Tại em gõ bé quá. Lại đây nào. |
| story_arena_reply.wav | 3,6 giây | Hoàng hậu gõ lại hai nhịp của mình! / Chính nó là máy phát. Phải cắt sóng! |
| story_arena_listen.wav | 3,6 giây | Hoàng hậu ho y hệt Minh. Rồi… / Nó ra lệnh cập bến bằng giọng mình! |
| story_arena_skip.wav | 3,6 giây | Hoàng hậu gõ lên vách. Từ trên loa, / giọng mình ra lệnh cập bến! |
| story_restored.wav | 3,6 giây | Linh — Có điện rồi. An, nghe chị không? / …Có tiếng gõ bên kia vách. |
| story_restored_late.wav | 2,5 giây | Linh — Có điện rồi! An, lại đây. |
| story_queen.wav | 3,6 giây | Hoàng hậu — Ai còn tỉnh… / …gõ lên kính một lần nhé. |

## Ba ký ức

Mỗi cảnh có bốn câu, lần lượt bắt đầu ở giây 0, 3,5, 7 và 10,5. Thu mỗi câu trong khoảng 3 giây. Tên tệp ghi số cảnh rồi đến số câu. Các hậu tố phân biệt những cách chơi khác nhau. Mỗi lượt chỉ phát một biến thể cho mỗi câu. Có thể bỏ qua cảnh bằng Enter, bấm chuột hoặc cử chỉ OK.

| Tệp tùy chọn | Người nói | Câu cần thu |
|---|---|---|
| memory_1_1.wav | Ben | Lúc đèn tắt… ai gõ bên kia vách nhỉ? |
| memory_1_2.wav | Linh | Hồi bé, An cứ sợ tôi đi mất. |
| memory_1_2_alone.wav | Ben | Linh vẫn trong khoang. Cô ấy vẽ gì kia? |
| memory_1_3.wav | Linh | Tôi để đèn sáng. Thế là nó biết chị còn đây. |
| memory_1_3_alone.wav | Ben | Một bóng đèn… và tên An bên cạnh. |
| memory_1_4.wav | Linh | Ben, thử nháy đèn đi. Em tôi đang đợi. |
| memory_1_4_alone.wav | Ben | Có lẽ mình vẫn báo được cho An. |
| memory_1_4_alone_lit.wav | Ben | An thấy đèn rồi. Giờ mình phải tìm cô ấy. |
| memory_1_4_lit.wav | Linh | An thấy đèn rồi. Cảm ơn cậu, Ben. |
| memory_2_1.wav | Minh | Tôi nhớ lúc đứt mic. Tôi còn đang ho dở. |
| memory_2_1_ben.wav | Ben | Dây mic của Minh đứt rồi. Vậy mà… |
| memory_2_2.wav | Loa | Khụ… An toàn rồi. Cứ cập bến. |
| memory_2_3.wav | An | Tiếng ho của bác sĩ. Rồi đến giọng anh. |
| memory_2_3_ben.wav | Ben | Nó ghép tiếng ho của Minh với giọng mình. |
| memory_2_4.wav | Ben | Từng nhịp thở đều khớp. Tín hiệu đến từ tổ. |
| memory_2_4_uncertain.wav | Ben | Phía tổ có gì mà loa cứ gọi tàu vào? |
| memory_3_1.wav | Ben | Lúc áp tay lên kính, mình đã hứa gì nhỉ? |
| memory_3_2.wav | Ben | Tôi sẽ đưa cả ba về. |
| memory_3_3.wav | An | Chị vẫn để đèn cho em à? |
| memory_3_3_alone.wav | Ben | Ba ô kính lạnh ngắt. Cả ba vẫn đang đợi. |
| memory_3_3_an.wav | An | Anh Ben, mình quay lại đón chị Linh nhé? |
| memory_3_3_linh.wav | Linh | Tôi để đèn sáng. Lúc quay lại, An sẽ thấy. |
| memory_3_3_minh.wav | Minh | Hai chị em vẫn đang đợi mình, Ben. |
| memory_3_4.wav | Linh | Ừ. Lần này chị đi về cùng em. |
| memory_3_4_alone.wav | Ben | Mình phải nhớ cả ba tọa độ. |
| memory_3_4_one.wav | Ben | Hai người vẫn ở lại. Mình còn nhớ đường về. |
| memory_3_4_two.wav | Ben | Còn một người. Mình chưa giữ trọn lời. |
