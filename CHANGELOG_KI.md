# Kẻ Săn Alien — bản Ki kiểm tra và sửa tiếp (13/12/2026)

Nguồn: KeSanAlien_Webcam_TwoHand_Enhanced.zip tải từ đoạn ChatGPT
"Hoàn thiện webcam game" (7.2 MB, 230 file). Đã kiểm tra nội dung ZIP,
không chỉ dựa vào thẻ tải xuống.

## Đã xác minh trong ZIP
- ke_san_alien_contra.py (1.688 dòng), kiem_tra_webcam.py, tests/, README,
  README_WEBCAM.md, requirements, script cài/chạy.
- assets/characters/: ben, crystal, demon, ghost, golem, hunter
  (mỗi bộ 34 frame idle/run/attack/skill).
- 3 chương, cứu 3 phi hành đoàn, boss Hoàng hậu Alien, 7 dạng biến hình,
  webcam 2 tay MediaPipe (FIST/GUN/OPEN/V/PINCH), YOLO bottle/cup,
  book/remote, cell phone, fallback chuột/bàn phím khi mất webcam.
- py_compile: OK. Chưa chạy được test gameplay trong môi trường kiểm tra
  vì không có pygame/webcam; cần test trên máy Windows của Trường.

## Ki đã sửa trong bản v2 này
- Thêm màn hình TẠM DỪNG: ESC/P tạm dừng/tiếp tục, R chơi lại, M về menu.
  Trước đó ESC thoát game luôn.
- Sửa hướng dẫn tay trái ở menu cho đúng cử chỉ thật:
  FIST chạy trái, GUN chạy phải, OPEN đứng yên, V nhảy.
- Sửa HUD bị chồng chữ: danh sách chiêu chuyển xuống dưới bảng trạng thái tay.
- Phân biệt tạm thời Swampfire (tint xanh lửa) và Humungousaur
  (tint nâu đá) vì hai dạng vẫn dùng chung sprite golem cũ.

## Việc tiếp theo trên máy Trường
1. Giải nén, chạy: python kiem_tra_webcam.py
2. Chạy thử chuột trước: python ke_san_alien_contra.py --mouse
3. Chạy webcam: python ke_san_alien_contra.py
4. Gửi lại ảnh màn hình/lỗi, FPS và cử chỉ nào nhận sai để sửa tiếp.
