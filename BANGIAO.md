# Bàn giao Kẻ Săn Alien • 15/12/2026

- Chạy bằng chay_game_cu_chi.bat hoặc chay_game_chuot.bat. Mã chính trong ke_san_alien_contra.py.
- v41_respawn.py và v41_save.py quản lý lịch hồi sinh 10/9/8 giây, cảnh báo 3 giây, chỉ thưởng lần đầu. Hai vùng đầu có 10 và 14 quái tuần tra. Vùng Boss tăng nhịp gọi lính và giới hạn lính từ 3 lên 4.
- 15/15 bài tuần tra, Boss, một và hai tay đạt trên bản sao. Đang ghép chương 4 và 5 sau cổng Hoàng hậu.
- Kiểm tra trong bản sao không chứa save*.json* hay gesture-overrides.json. Từ thư mục game, đặt SDL_VIDEODRIVER và SDL_AUDIODRIVER bằng dummy, PYTHONPATH bằng thư mục game rồi chạy `python -m unittest discover -s tests -p "test_*.py"`.
