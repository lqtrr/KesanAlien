"""Generate Vietnamese audio review, local comparison player and offline mix proof."""
import json
import os
import sys
import wave
from html import escape
from pathlib import Path
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
from audio_lab import EVENTS, ROOT, _measure, _decode, SAMPLE_RATE
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]
from test_audio_mix import dense_mix, AudioManager

config = json.loads((ROOT / 'audio-config.json').read_text(encoding='utf8'))['events']

def write(name, rows):
    (ROOT.parent/name).write_text('\n'.join(rows)+'\n', encoding='utf8')

sources = ["# Nguồn âm thanh • 15/12/2026", "",
    'Đối chiếu trang tải gốc và giấy phép ngày 15/12/2026. Thư mục assets/audio_candidates lưu bản HTML dùng khi kiểm tra. Cột nguồn bên dưới ứng với tác giả, URL và giấy phép của từng hàng.',
    '',
    '- Kenney • [Sci-fi Sounds](https://kenney.nl/assets/sci-fi-sounds), trang tải ghi “CC0 License”. License.txt trong gói ghi “License: (Creative Commons Zero, CC0)”.',
    '- rubberduck • [50 CC0 Sci-Fi SFX](https://opengameart.org/content/50-cc0-sci-fi-sfx), ô giấy phép ghi “CC0”. [Gói gốc](https://opengameart.org/sites/default/files/sci-fi-sfx.zip).',
    '- [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) cho phép dùng thương mại. Hai bộ đều không bắt buộc ghi công.',
    '- Âm nội bộ do tools/audio_lab.py tổng hợp từ sóng, nhiễu và bộ lọc, không cần tệp mẫu bên ngoài.',
    '- [Xbox Accessibility Guideline 103](https://learn.microsoft.com/en-us/xbox/accessibility/xbox-accessibility-guidelines/103) gợi ý kết hợp cảnh báo nghe được với hình ảnh. Áp dụng vào hướng tiếp cận của quái, đèn báo nhịp gõ và các mốc tiến độ.',
    '', '|Sự kiện|Tên tệp|Nguồn|Ngày tải hoặc tạo|Kết quả|','|---|---|---|---|---|']
roles=dict(charge='Nâng cao độ, báo tụ lực',release='Bật nhanh, dứt khoát',hit='Va đập chắc, đuôi ngắn',ready='Âm sáng, báo sẵn sàng',warning='Nhịp gấp, tách khỏi nền',door='Tiếng khóa cơ trượt',impact='Khô, đột ngột, ít vang',transform='Dâng mạnh, mở rộng',shield='Va đập lan trên khiên',power='Tăng áp',success='Giải tỏa, tín hiệu rõ',progress='Nhịp ngắn, đều',radio='Rè nhẹ, độ trễ kim loại',ui='Gọn, không lấn thoại',alarm='Báo nguy khẩn',ambience='Lạnh, xa',beep='Nhịp đáp ngắn',boss='Nặng, đe dọa',finisher='Trầm, dư chấn dài',loss='Cao độ hạ thấp')
priority=dict(critical='Khẩn', high='Cao', normal='Vừa',low='Thấp')
events=['# Sự kiện âm thanh','', 'Mỗi mã phát qua AudioManager.play_event hoặc tên tương thích trong play_sfx. Các mốc đo và ứng viên nằm trong DO_AM_THANH.md.', '', '|Mã|Tín hiệu|Cảm giác|Độ dài mục tiêu|Ưu tiên|', '|---|---|---|---:|---|']
html=['''<!DOCTYPE html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Phòng nghe • Kẻ săn Alien</title>
<style>body{background:#081624;color:#e4f5f9;font:16px system-ui;margin:3% auto;width:min(95%,1160px)} h1{color:#86f5ce}article{padding:1em 0;border-top:1px solid #34526b}section{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(min(100%,310px),1fr))}div,input{background:#102a40;padding:14px;border-radius:12px;border:1px solid #36607e;color:inherit;overflow-wrap:anywhere}div:first-child{border-color:#66e8b7}audio{width:100%;height:38px;margin-top:.7rem}code,small{color:#a1e6d8}p{line-height:1.55}input{font:inherit;width:90%}</style>
<h1>Phòng nghe • Kẻ săn Alien</h1><p>59 tín hiệu · 177 bản đo. Nghe lần lượt từng phiên bản ở âm lượng vừa phải. Để đổi, sửa giá trị <code>stem</code> của đúng sự kiện trong <code>audio-config.json</code> thành mã bên dưới và mở lại game. Các phương án thay thế đi cùng bộ nghe thử trong <code>assets/audio_candidates/preview</code>. Khi dùng bản nguồn riêng, chép thư mục preview vào đúng đường dẫn trước khi đổi.</p>
<input type="search" placeholder="Tìm Linh, Boss, dạng hoặc mã âm…" aria-label="Tìm âm thanh">''']
first='linh_targeted linh_hit linh_guard_block linh_power_complete checkpoint knock_mystery fake_ben_signal boss_phase2 boss_finisher oxygen_pickup'.split()
for event in sorted(EVENTS, key=lambda e:first.index(e['id']) if e['id'] in first else 10):
    k=event['id']
    d=config[k]
    label=event['label']
    if ' / ' in label:
        name,action=label.split(' / ')
        label=('Ben' if name=='human' else name.title())+' • '+dict(charge='Tụ',release='Bung',hit='Trúng',cooldown='Sẵn sàng')[action]
    events.append(f"|{k}|{label}|{roles[event['role']]}|{event['target_s']} s|{priority[event['priority']]}|")
    html.append(f'<article><h3>{escape(label)} <small> / {k}</small></h3><section>')
    for j,c in enumerate(d['candidates']):
        stem=('v41' if not j else f'alt{j}')+'_'+k
        folder='assets/audio_new/' if not j else 'assets/audio_candidates/preview/'
        path=folder+stem+'.wav'
        with wave.open(str(ROOT/path)) as w:
            assert w.getframerate()==48000 and w.getnchannels()==2 and w.getnframes()>0
        result='Chọn' if not j else f'Loại {j}'
        sources.append(f"|{k}|{c['name']}|{c['source']}|15/12/2026|{result}|")
        html.append(f'''<div><strong>{result} · {c['score']:.2f}/8</strong><p>{escape(c['name'])}<br><small>{escape(c['source'])}</small></p><code>{stem}</code><audio aria-label="{stem}" controls preload="none" src="{path}"></audio></div>''')
    html.append('</section></article>')
html.append('''<script>document.addEventListener('play', e=>document.querySelectorAll('audio').forEach(a=>{if(a!==e.target)a.pause()}),true);document.querySelector('input').oninput=e=>document.querySelectorAll('article').forEach(a=>a.hidden=!a.textContent.toLowerCase().includes(e.target.value.toLowerCase()));</script></html>''')
(ROOT/'audio_preview.html').write_text('\n'.join(html), encoding='utf8')
write('AM_THANH_NGUON.md', sources)
events.extend(['','## Nhạc theo khu vực','', 'Bốn vòng nền từ game gồm sảnh, nhà chứa, phòng thí nghiệm và tổ. Mỗi vòng có thêm signal tạo không gian, pulse tăng theo nguy hiểm ngoài sảnh, surge chỉ vào ở giai đoạn hai của Boss. Đổi vùng bằng hai nhóm kênh chạy song song 1,4 giây. Đây là nhạc đã có trong dự án.'])
write('SU_KIEN_AM_THANH.md', events)
report = ROOT.parent/'DO_AM_THANH.md'
start = report.read_text(encoding='utf8').split('## Trộn thử')[0]
base = start.split('## Mốc đo hiện có')[-1].split('## Giới hạn xác nhận')[0]
measure = dense_mix(AudioManager())
review = ['## Trộn thử', '', 'Lệnh kiểm tra nằm trong tests/test_audio_mix.py, hàm dense_mix. Đã cộng PCM theo mức kênh thực của Pygame với nhạc tổ giai đoạn hai, Big Chill, Humungousaur, Feedback, cảnh báo Linh lệch trái và tín hiệu thay giọng 05_fake_ben trên kênh thoại. Đo RMS trong 360 ms trùng nhau, không có bản thu lời người thật.', '',f"- Kênh thoại cao hơn phần còn lại {measure['voice_db']:.2f} dB. Cảnh báo Linh cao hơn nhạc và hiệu ứng còn lại {measure['warning_db']:.2f} dB khi tách kênh thoại.",f"- Đỉnh tổng {measure['peak_db']:.2f} dBFS, {measure['clips']} mẫu chạm ngưỡng. Kết quả chỉ áp dụng cho phép thử này.", '', '### Mười âm ưu tiên • chờ người dùng thử loa và tai nghe', '', *[f'{i+1}. {k}' for i,k in enumerate(first)], '', '### Ứng viên sát điểm • chênh không quá 0,5/8', '']
for k,d in config.items():
    x,y=d['candidates'][:2]
    if x['score']-y['score']<=.5:
        review.append(f"- {k} • {x['name']} {x['score']:.2f}, thử alt1_{k} ({y['name']}) {y['score']:.2f}")
review.extend(['','### Đầu ra đã chuẩn hóa', '', '|Mã|LUFS|Đỉnh dBFS|Centroid Hz|Click biên|','|---|---:|---:|---:|---:|'])
for k,d in config.items():
    m=_measure(*_decode(ROOT/'assets'/'audio_new'/('v41_'+k+'.wav')))
    review.append(f"|{k}|{m['lufs']:.1f}|{m['peak_dbfs']:.2f}|{m['centroid_hz']:.0f}|{m['end_jump']:.3f}|")
write('DO_AM_THANH.md', [start]+review)
write('AM_THANH_HIEN_TRANG.md', ['# Khảo sát âm thanh V4.1','','Pygame phát âm qua AudioManager. Bảng dưới đo cả 72 WAV cũ, chuyển bản đo về 48 kHz để áp dụng trọng số K. Không ghi lại tệp gốc. Đã tính LUFS không dùng cổng loại đoạn im để so sánh cả âm ngắn.', '', '## Nơi phát', '', '- ke_san_alien_contra.py gọi play_skill cho đánh, giữ khiên và lướt, play_enemy_attack cho quái và Boss, play_transform cho đổi dạng. form_cues.py tạo chuỗi nốt riêng từng dạng, AudioManager._intro_sound tạo tiếng kính và tiếng vọng hoặc nạp lời thoại WAV.', '- play_bgm nạp loop, signal, pulse, surge theo khu vực. update_mix thay đổi tầng nhạc khi đến gần địch. play_sfx và play_event phát cảnh báo, cứu hộ, cửa và giao diện. Repair.tick và advance báo quái đến, nối nguồn và chặn đòn.', '', '## Vì sao khó nghe', '', 'Nhạc tổ có bốn lớp cùng phát lúc Boss nổi giận. Bốn lớp loop, signal, pulse và surge lần lượt đạt −15,5, −15,9, −15,8 và −14,3 LUFS trước điều chỉnh. Khi cộng trực tiếp, các lớp này dễ lấn âm ngắn. Bản trước dùng chung tiếng trúng cho nhiều dạng và có ba sự kiện cùng dùng teleport_01.ogg. Bản mới tách ba âm này, nén mức nhạc khi có lời, dành kênh riêng cho cảnh báo và phân biệt âm trúng theo dạng. Cần nghe thực tế để xác nhận cảm nhận.', '', base])
print(measure)

