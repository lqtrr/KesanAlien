"""
KẺ SĂN ALIEN – BẢN CONTRA (cuộn ngang) – Hand Tracking + Object Detection
==========================================================================
Chạy:  python ke_san_alien_contra.py            (webcam, dùng 2 tay)
       python ke_san_alien_contra.py --yolo     (bật nhận diện vật thể thật)
       python ke_san_alien_contra.py --mouse    (không webcam: chuột + bàn phím)
Cài:   pip install pygame numpy opencv-python mediapipe==0.10.14 ultralytics

CỐT TRUYỆN: Trạm không gian bỏ hoang bị Alien chiếm. Bạn mang thiết bị biến hình
(Omnitrix) đi xuyên 3 chương, cứu 3 thành viên phi hành đoàn và hạ Hoàng hậu Alien.

TAY TRÁI = DI CHUYỂN (cử chỉ tĩnh, không cần hiệu chỉnh)
  FIST = chạy trái | GUN = chạy phải | OPEN = đứng yên | V = nhảy
  Omnitrix đầy: PINCH trái 0,5 s rồi thả. Giơ 1-5 ngón trái và PINCH phải 0,7 s.
  Big Chill bay theo độ cao cổ tay trái.
        1=Swampfire 2=Humungousaur 3=Big Chill 4=Feedback 5=Way Big
  ALIEN X trong bảng chọn: điện thoại (YOLO) hoặc hai nắm tay 0,9 s.

TAY PHẢI = CHIẾN ĐẤU (GUN ngắm theo hướng ngón trỏ)
  GUN = bắn | FIST = cận chiến | OPEN = phòng thủ | V = kỹ năng
  PINCH gần khoang cứu hộ = cứu người, tại trạm = oxy 0,6 s, gần cửa = mở cửa 1 s

VẬT THỂ THẬT (Object Detection, cần --yolo):
  Chai nước -> nạp oxy; điện thoại -> hồi 25 máu; sách/remote -> mở cửa
  Điện thoại cũng chọn Alien X khi đang mở vòng biến hình.

PHÍM (--mouse): A/D chạy, W/SPACE nhảy, S xuống | chuột: ngắm | chuột trái=bắn
  F=đấm  X(giữ)=phòng thủ  R=đặc biệt  Q=lướt  E=cứu người
  1-5 chọn dạng, 6=Alien X khi Omnitrix đầy | O=chai  B=sách  K=điện thoại | ESC/P tạm dừng
Nhân vật/hiệu ứng là hình vẽ minh họa bằng hình khối đơn giản (placeholder), bạn thay
bằng sprite của riêng nhóm khi làm đồ án thật.
"""
import sys, time, math, random, threading, argparse, os
from collections import deque
import pygame
from form_cues import play_form
from v41_rescue import Repair
from hud_v3 import draw_hud
from story_v41 import Story, TEXT as STORY_TEXT, PODS as STORY_PODS, CREW as STORY_CREW
from v41_queen import QueenPatterns
import v41_zones as zones
from v41_respawn import EXTRA_SPAWNS, Patrols
from v41_extension import NAMES as ROOM_NAMES, preload_decks
from v41_ending import RescueEnding
from v41_hand_profile import HandProfile, HandTracker, POSES as HAND_POSES
from v41_sprites import SpriteEngine, actor_pivot, CLIPS as COMBAT_CLIPS
from v41_world import WorldRenderer
from v41_ui import UIManager
from v41_audio import AudioManager
from v41_save import SaveManager
from v41_input import InputController
from gesture_kit import KitHand, PalmStick

W, H = 960, 540
GROUND_Y = 440
LEVEL_W = 5500
CHAPTER_X = [0, 2400, 4400]
CHAPTER_NAMES = ["CHƯƠNG 1: Khoang đáp", "CHƯƠNG 2: Phòng thí nghiệm", "CHƯƠNG 3: Hoàng hậu Alien"]
CHECKPOINTS = [120, 2420, 4420]
LAMP_X = 1680
STATIONS = {1500: 'Hộp đen', 1950: 'Hộp đen', 2080: 'Hộp đen đã ghép',
            3480: 'Tín hiệu giả', 4010: 'Tín hiệu giả', 4060: 'Đã ngắt sóng giả', 120: 'Khoang đáp', 990: 'Khoang 01 · Linh', 1200: 'Linh đã nối nguồn', 1680: 'Đèn liên lạc',
            2240: 'Trạm oxy', 2420: 'Bảng điện', 2690: 'Khoang 02 · Minh',
            3240: 'Cửa cách ly', 4190: 'Khoang 03 · An', 4420: 'Lối vào tổ', 4640: 'Hoàng hậu'}


def station_name(campaign):
    if campaign.get('chapter') in ROOM_NAMES:
        step = campaign.get('extension_step', 0)
        label = f'Trạm {step + 1}/3' if step < 3 else 'Cổng ra'
        return ROOM_NAMES[campaign['chapter']] + ' · ' + label
    if campaign.get('defend_linh'):
        return 'Bảo vệ Linh'
    if campaign.get('boss_phase') == 2:
        return 'Hoàng hậu · Pha 2'
    seen = campaign.get('story', {}).get('seen', [])
    for index, name in enumerate(('Hộp đen', 'Tín hiệu giả')):
        if f'relay_{index}_0' in seen and f'relay_{index}_3' not in seen:
            count = sum(f'relay_{index}_{i}' in seen for i in (1, 2))
            return f'{name} · Trạm {count + 1}/3'
    return STATIONS.get(campaign.get('checkpoint_x'), 'Chương ' + str(1 + campaign.get('chapter', 0)))

GATE_X, GAS = 3300, (2430, 3060)
OXY_STATION = (2380, GAS[0])  # First safe ground after the second gap.
OXY_STATION_V41 = (2190, 2310)  # V4.1 oxygen station before the second gap (x=2250).
POWER_X, JAMMER_X = 2400, 4720
BOSS_X, ARENA_L = 4620, 4560
OXY_OBJECTS, GATE_OBJECTS, KEY_OBJECTS = {"bottle", "cup"}, {"book", "remote"}, {"cell phone", "phone"}
YOLO_TARGET_CLASSES = frozenset({"cell phone", "bottle", "cup", "book", "remote"})
YOLO_MIN_CONFIDENCE = {"cell phone": .34, "bottle": .32, "cup": .40, "book": .36, "remote": .40}
GROUND_SEGS = [(0, 1300), (1385, 2300), (2380, 3100), (3170, LEVEL_W)]
PLATFORMS = [(600, 365, 170), (900, 310, 150), (1700, 360, 190), (1960, 300, 150), (2600, 365, 170),
             (3400, 335, 200), (3800, 275, 150), (4080, 345, 170)]
SPAWNS = [("walker", 700), ("walker", 1000), ("flyer", 1150), ("walker", 1500), ("walker", 1750),
          ("flyer", 1900), ("brute", 2100), ("stealth", 2520), ("walker", 2650), ("flyer", 2800),
          ("stealth", 2950), ("walker", 3420), ("brute", 3600), ("flyer", 3750), ("walker", 3950),
          ("stealth", 4100), ("walker", 4300)]
CREW_X = [1050, 2750, 4250]


def stable_yolo_labels(present, history):
    """Require the same COCO class in at least two of the last three inferences."""
    stable = set()
    for name in YOLO_TARGET_CLASSES:
        samples = history.setdefault(name, deque(maxlen=3))
        samples.append(name in present)
        if sum(samples) >= 2:
            stable.add(name)
    return stable

FORMS = {
    "human":        dict(vn="Ben", col=(90, 210, 120), spd=255, jump=660, size=(34, 64), dur=0, dmg_in=0.95),
    "swampfire":    dict(vn="Swampfire", col=(255, 140, 40), spd=245, jump=650, size=(40, 78), dur=26, dmg_in=0.75),
    "humungousaur": dict(vn="Humungousaur", col=(240, 120, 60), spd=215, jump=610, size=(60, 100), dur=26, dmg_in=0.45),
    "bigchill":     dict(vn="Big Chill", col=(150, 220, 255), spd=265, jump=0, size=(42, 80), dur=24, dmg_in=0.75),
    "feedback":     dict(vn="Feedback", col=(255, 240, 80), spd=275, jump=670, size=(36, 72), dur=26, dmg_in=0.75),
    "waybig":       dict(vn="Way Big", col=(235, 235, 255), spd=165, jump=500, size=(100, 180), dur=22, dmg_in=0.30),
    "alienx":       dict(vn="Alien X", col=(255, 60, 90), spd=255, jump=690, size=(46, 86), dur=20, dmg_in=0.65),
}
FINGER_FORM = {1: "swampfire", 2: "humungousaur", 3: "bigchill", 4: "feedback", 5: "waybig", 6: "alienx"}
ABIL = {
    "human": ["Súng blaster", "Đấm", "Khiên năng lượng", "Radar quét", "Lướt né"],
    "swampfire": ["Cầu lửa", "Đấm lửa", "Tái sinh (hồi máu)", "Roi dây leo", "Sóng lửa"],
    "humungousaur": ["Ném đá", "Đấm nghiền", "Giáp dày", "Cuồng nộ (to hơn)", "Húc tới"],
    "bigchill": ["Mảnh băng", "Vuốt băng", "Xuyên vật thể", "Hơi thở băng", "Lao bay"],
    "feedback": ["Tia điện lan", "Đấm điện", "Hấp thụ đạn", "Xả điện", "Giật lao tới"],
    "waybig": ["Tia vũ trụ", "Giậm chân", "Tường vũ trụ", "Nổ vũ trụ", "Quét tay"],
    "alienx": ["Đạn thực tại", "Đấm thực tại", "Bất khả xâm phạm", "Ngưng đọng thời gian", "Dịch chuyển"],
}
GUARD = {"human": "shield", "swampfire": "regen", "humungousaur": "armor", "bigchill": "ghost",
         "feedback": "absorb", "waybig": "cosmic", "alienx": "godguard"}
SHOT_RANGE = dict(human=340, swampfire=300, humungousaur=260, bigchill=320,
                  feedback=290, waybig=380, alienx=360)
PRIMARY = {  # cd, dmg, tốc độ, bán kính, màu, ...
    "human":        dict(cd=.20, dmg=1.5, speed=680, r=5, col=(120, 255, 200)),
    "swampfire":    dict(cd=.30, dmg=2.25, speed=550, r=8, col=(255, 150, 40), burn=True),
    "humungousaur": dict(cd=.60, dmg=5.5, speed=460, r=14, col=(160, 140, 120), grav=500, heavy=True),
    "bigchill":     dict(cd=.20, dmg=1.4, speed=670, r=6, col=(170, 235, 255), freeze=1.2),
    "feedback":     dict(cd=.30, dmg=2.5, speed=720, r=7, col=(255, 255, 90), chain=True),
    "waybig":       dict(cd=.20, dmg=2.0, speed=920, r=10, col=(255, 255, 255), pierce=True),
    "alienx":       dict(cd=.30, dmg=3.25, speed=820, r=9, col=(255, 70, 90), pierce=True, heavy=True),
}
MELEE = {  # tầm, dmg, cd, rung, nặng, đốt, đóng băng, điện
    "human": (52, 3, .40, 0, False, False, 0, False),
    "swampfire": (68, 4, .5, 0, False, True, 0, False),
    "humungousaur": (98, 8, .7, 8, True, False, 0, False),
    "bigchill": (62, 3, .4, 0, False, False, 1.5, False),
    "feedback": (66, 4, .5, 0, False, False, 0, True),
    "waybig": (145, 9, .8, 14, True, False, 0, False),
    "alienx": (82, 5, .5, 6, True, False, 0, False),
}
ESPEC = {
    "walker":  dict(w=34, h=58, hp=3, spd=72, col=(190, 80, 200), en=15),
    "flyer":   dict(w=38, h=26, hp=2, spd=105, col=(230, 120, 70), en=12),
    "stealth": dict(w=34, h=58, hp=3, spd=92, col=(120, 100, 200), en=18),
    "brute":   dict(w=64, h=84, hp=12, spd=60, col=(200, 60, 60), en=25),
    "boss":    dict(w=150, h=190, hp=75, spd=58, col=(255, 70, 110), en=0),
}


def clamp(v, a, b): return max(a, min(b, v))
def lerp(a, b, t): return a + (b - a) * t


def ease_back(x):
    c1 = 1.70158
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


# =============================================================================
# 1. NHẬN DẠNG CỬ CHỈ (hàm thuần – dễ kiểm thử)
# =============================================================================
def _d(a, b): return math.hypot(a[0] - b[0], a[1] - b[1])


FINGERS = {"index": (8, 6), "middle": (12, 10), "ring": (16, 14), "pinky": (20, 18)}


def finger_states(lm):
    w = lm[0]
    return {n: _d(lm[t], w) > _d(lm[p], w) * 1.15 for n, (t, p) in FINGERS.items()}


def thumb_extended(lm):
    return _d(lm[4], lm[17]) > _d(lm[3], lm[17]) * 1.1


def count_fingers(lm):
    return sum(finger_states(lm).values()) + (1 if thumb_extended(lm) else 0)


def classify_static(lm):
    size = _d(lm[0], lm[9]) + 1e-6
    # chụm ngón: đầu ngón cái sát đầu ngón trỏ VÀ ngón trỏ chưa cuộn chặt (để không nhầm với nắm đấm)
    if _d(lm[4], lm[8]) < 0.25 * size and _d(lm[8], lm[0]) > _d(lm[6], lm[0]) * 0.85:
        return "PINCH"
    f = finger_states(lm)
    n = sum(f.values())
    if f["index"] and not (f["middle"] or f["ring"] or f["pinky"]):
        return "GUN"
    if f["index"] and f["middle"] and not (f["ring"] or f["pinky"]):
        return "V"
    if n == 4:
        return "OPEN"
    if n == 0:
        return "FIST"
    return "NONE"


def quantize8(vx, vy):
    """Hướng ngón trỏ -> 1 trong 8 hướng (kiểu Contra)."""
    if abs(vx) + abs(vy) < 1e-6:
        return None
    k = round(math.atan2(vy, vx) / (math.pi / 4)) % 8
    dx, dy = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)][k]
    n = math.hypot(dx, dy)
    return (dx / n, dy / n)


class Debounce:
    def __init__(self, n=3, init="NONE"):
        self.n, self.cur, self.cand, self.cnt = n, init, init, 0

    def update(self, g):
        if g == self.cur:
            self.cand, self.cnt = g, 0
            return self.cur
        self.cnt = self.cnt + 1 if g == self.cand else 1
        self.cand = g
        if self.cnt >= self.n:
            self.cur, self.cnt = g, 0
        return self.cur


class SwipeDetector:
    """Cử chỉ ĐỘNG: xét quỹ đạo cổ tay trong cửa sổ thời gian trượt."""
    def __init__(self, axis="x", min_d=0.30, window=0.35, cooldown=0.8, sign=None):
        self.axis, self.min_d, self.window, self.cooldown, self.sign = axis, min_d, window, cooldown, sign
        self.buf, self.cool_until = deque(), 0.0

    def reset(self): self.buf.clear()

    def update(self, pt, t):
        self.buf.append((t, pt[0], pt[1]))
        while self.buf and t - self.buf[0][0] > self.window:
            self.buf.popleft()
        if t < self.cool_until or len(self.buf) < 4:
            return False
        dx, dy = self.buf[-1][1] - self.buf[0][1], self.buf[-1][2] - self.buf[0][2]
        main, other = (dx, dy) if self.axis == "x" else (dy, dx)
        if abs(main) > self.min_d and abs(other) < abs(main) * 0.6 and (self.sign is None or main * self.sign > 0):
            self.cool_until = t + self.cooldown
            self.buf.clear()
            return True
        return False


# =============================================================================
# 2. NGUỒN ĐẦU VÀO: WEBCAM 2 TAY - CỬ CHỈ TĨNH (MediaPipe + YOLO) hoặc CHUỘT/PHÍM
# =============================================================================
class CameraInput:
    """Webcam hai tay: tay trái di chuyển, tay phải chiến đấu.

    Đọc camera ở luồng nền để không khóa vòng lặp Pygame. Nếu camera mất
    khung hình liên tục, đặt failed_reason để main() tự chuyển sang MouseInput.
    """
    name = "WEBCAM"

    def __init__(self, cam=0, use_yolo=False):
        import cv2, mediapipe as mp
        self.cv2, self.mp = cv2, mp
        self.hand_tracker = HandTracker()
        self.hand_mode = 'auto'
        # CAP_DSHOW thường khởi tạo ổn định hơn trên Windows; fallback backend mặc định.
        self.cap = cv2.VideoCapture(cam, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(cam)
        if not self.cap.isOpened():
            self.cap.release()
            raise RuntimeError(f"Không mở được webcam số {cam}. Hãy kiểm tra quyền Camera hoặc thử --cam 1.")
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        ok, first_frame = self.cap.read()
        if not ok or first_frame is None:
            self.cap.release()
            raise RuntimeError(f"Webcam số {cam} mở được nhưng không đọc được hình ảnh.")
        self.first_frame = first_frame
        try:
            self.hands = mp.solutions.hands.Hands(
                static_image_mode=False, max_num_hands=2, model_complexity=0,
                min_detection_confidence=0.60, min_tracking_confidence=0.55)
        except Exception:
            self.cap.release()
            raise
        self.yolo = None
        self.yolo_warning = ""
        if use_yolo:
            try:
                from ultralytics import YOLO
                self.yolo = YOLO("yolov8n.pt")
            except Exception as e:
                self.yolo_warning = f"YOLO chưa bật được; chạy cai_dat_yolo.bat: {e}"
                print("[!]", self.yolo_warning)
        self.dbR, self.dbL, self.dbF = Debounce(3), Debounce(3), Debounce(4, -1)
        self.swR = SwipeDetector("x", 0.30, 0.35, 0.8)
        self.gesture_left = KitHand(first_frame.shape[0])
        self.gesture_right = KitHand(first_frame.shape[0])
        self.right_pose = KitHand(first_frame.shape[0])
        self.palm_stick = PalmStick(first_frame.shape[0])
        self.stick_reset = False
        self.gesture_group = "pose"
        self.gesture_context = "COMBAT"
        self.gesture_event_until = 0.0
        self.gesture_event = None
        self.prev_lg = "NONE"
        self.seen, self.lock = {}, threading.Lock()
        self.yolo_event = threading.Event()
        self.yolo_frame = None
        self.yolo_boxes = []
        self.yolo_updated = 0.0
        self.yolo_history = {}
        self.failed_reason = ""
        self.read_failures = 0
        self.state = dict(has_L=False, has_R=False, move=0, fly=0, jump=False,
                          aim_vec=None, rg="NONE", lg="NONE", fingers=-1,
                          r_swipe=False, both_fists=False, preview=None, fps=0.0,
                          calib=False, camera_error="", yolo_warning=self.yolo_warning,
                          left_gesture=None, right_gesture=None, action_gesture=None,
                          object_gesture=None, gesture_context="COMBAT", gesture_group="pose")
        self.running = True
        self.yolo_thread = None
        if self.yolo is not None:
            self.yolo_thread = threading.Thread(target=self._yolo_loop, name="KeSanAlienYOLO", daemon=True)
            self.yolo_thread.start()
        self.thread = threading.Thread(target=self._loop, name="KeSanAlienCamera", daemon=True)
        self.thread.start()

    def recalibrate(self):
        # Reacquire both hands on the next captured frame.
        with self.lock:
            self.state.update(has_L=False, has_R=False, r_swipe=False, jump=False)
            self.stick_reset = True
            self.seen.clear()

    def set_gesture_mode(self, context, group):
        """Select one Gesture Kit group for the current game context."""
        context = str(context).upper()
        group = str(group).lower()
        if context not in {"MENU", "COMBAT", "INTERACTION"}:
            context = "COMBAT"
        if group not in {"pose", "action", "object"}:
            group = "pose"
        with self.lock:
            # Walking past a usable object must not re-centre the left hand.
            if (context == 'MENU') != (self.gesture_context == 'MENU'):
                self.stick_reset = True
            self.gesture_context = context
            self.gesture_group = group

    def _loop(self):
        cv2, mp = self.cv2, self.mp
        i, last, fps = 0, time.time(), 0.0
        frame = self.first_frame
        self.first_frame = None
        try:
            while self.running:
                if frame is None:
                    ok, frame = self.cap.read()
                    if not ok or frame is None:
                        self.read_failures += 1
                        if self.read_failures >= 25:
                            self.failed_reason = "Webcam bị ngắt hoặc không còn trả hình ảnh."
                            with self.lock:
                                self.state["camera_error"] = self.failed_reason
                            break
                        time.sleep(0.02)
                        continue
                    self.read_failures = 0
                captured = time.monotonic()
                frame = cv2.flip(frame, 1)
                res = self.hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                now = time.time()
                hs = {}
                if res.multi_hand_landmarks:
                    for hl, hd in zip(res.multi_hand_landmarks, res.multi_handedness):
                        label = hd.classification[0].label
                        hs[label] = [(pt.x, pt.y) for pt in hl.landmark]
                        mp.solutions.drawing_utils.draw_landmarks(frame, hl, mp.solutions.hands.HAND_CONNECTIONS)
                L, R = hs.get("Left"), hs.get("Right")
                L, R, solo, changed = self.hand_tracker.select(L, R, captured, self.hand_mode)
                with self.lock:
                    gesture_context = self.gesture_context
                    gesture_group = self.gesture_group
                    reset, self.stick_reset = self.stick_reset, False
                if reset or changed or not (L and R):
                    self.palm_stick.reset()
                    self.gesture_left.reset()
                    self.gesture_right.reset()
                    self.right_pose.reset()
                    self.gesture_event = None
                gesture_now_ms = captured * 1000.0
                aspect = frame.shape[1] / frame.shape[0]
                kit_l = self.gesture_left.update(L, gesture_now_ms, 'pose', aspect)
                kit_r = self.gesture_right.update(R, gesture_now_ms, gesture_group, aspect)
                # Keep the firing pose stable while switching between action and object recognition.
                kit_r['pose'] = self.right_pose.update(R, gesture_now_ms, 'pose', aspect)['pose']
                if self.gesture_event and self.gesture_event[0] != gesture_group:
                    self.gesture_event = None
                stick = self.palm_stick.update(L, gesture_now_ms, bool(R and gesture_context != 'MENU'), aspect)
                continuous = (not changed and L and R and self.state['has_L'] and self.state['has_R']
                              and captured - self.state.get("captured_at", 0) < .2)
                if not continuous:
                    self.dbR, self.dbL, self.dbF = Debounce(3), Debounce(3), Debounce(4, -1)
                    self.prev_lg = "NONE"
                    self.swR.reset()
                st = dict(captured_at=captured, solo=solo, has_L=L is not None, has_R=R is not None, move=0, fly=0,
                          jump=False, aim_vec=None, rg="NONE", lg="NONE", fingers=-1,
                          r_swipe=False, both_fists=False, calib=False,
                          left_gesture=kit_l.get('pose') or 'none', right_gesture=kit_r.get('pose') or 'none',
                          stick=stick, wrist_l=L[0] if L else None,
                          action_gesture=None, object_gesture=None,
                          gesture_context=gesture_context, gesture_group=gesture_group)

                # Group 2/3 events latch briefly so the 60 FPS game loop cannot
                # miss an action detected on a camera frame.
                event = kit_r.get('event')
                if event == 'one':
                    event = None
                if event:
                    self.gesture_event = (gesture_group, event)
                    self.gesture_event_until = time.monotonic() + (1.05 if gesture_group == "object" else .18)
                if self.gesture_event and time.monotonic() < self.gesture_event_until:
                    event_group, event_id = self.gesture_event
                    st["action_gesture" if event_group == "action" else "object_gesture"] = event_id
                elif self.gesture_event:
                    self.gesture_event = None

                def legacy_pose(hand, gesture):
                    if gesture in (None, "none"):
                        return "NONE"
                    mapping = {"fist": "FIST", "gun": "GUN", "open": "OPEN",
                               "pinch": "PINCH", "v": "V", "rock": "V",
                               "squeeze": "PINCH", "pick": "PINCH"}
                    if hand == "left" and gesture == "thumb":
                        return "V"
                    return mapping.get(gesture, "NONE")

                # TAY PHẢI: GUN=bắn, FIST=đấm, OPEN=phòng thủ, V=skill, PINCH=cứu.
                if R:
                    kit_rg = legacy_pose("right", kit_r.get("pose"))
                    st["rg"] = self.dbR.update(kit_rg if kit_rg != "NONE" else classify_static(R))
                    if st["rg"] == "GUN":
                        st["aim_vec"] = quantize8(R[8][0] - R[5][0], R[8][1] - R[5][1])
                    # Vuốt ngang chỉ là dash phụ khi đang OPEN; OPEN tĩnh vẫn phòng thủ.
                    if st["rg"] == "OPEN":
                        st["r_swipe"] = self.swR.update(R[0], now)
                    else:
                        self.swR.reset()
                else:
                    self.dbR.update("NONE")
                    self.swR.reset()

                # TAY TRÁI: FIST=trái, GUN=phải, OPEN=đứng, V=nhảy.
                # Đếm ngón độc lập với phân loại tĩnh để giữ lựa chọn Omnitrix 1-5.
                if L:
                    st["wrist_y"] = L[0][1]
                    kit_lg = legacy_pose("left", kit_l.get("pose"))
                    st["lg"] = self.dbL.update(kit_lg if kit_lg != "NONE" else classify_static(L))
                    st["fingers"] = self.dbF.update(count_fingers(L))
                    st["move"] = -1 if st["lg"] == "FIST" else 1 if st["lg"] == "GUN" else 0
                    st["jump"] = st["lg"] == "V" and self.prev_lg != "V"
                    self.prev_lg = st["lg"]
                else:
                    self.dbL.update("NONE")
                    self.dbF.update(-1)
                    self.prev_lg = "NONE"

                st["both_fists"] = st["lg"] == "FIST" and st["rg"] == "FIST"
                if st["object_gesture"] in {"squeeze", "pick"}:
                    st["rg"] = "PINCH"
                elif gesture_group == "object":
                    st["rg"] = "NONE"
                if st["action_gesture"] == "shoot":
                    st["rg"] = "GUN"
                elif st["action_gesture"] == "snap":
                    st["r_swipe"] = True

                # Queue only the newest frame. Inference runs in another thread
                # so a slower CPU cannot freeze hand tracking or trigger stale input.
                if self.yolo is not None and i % 12 == 0:
                    with self.lock:
                        self.yolo_frame = frame.copy()
                    self.yolo_event.set()
                with self.lock:
                    detections = list(self.yolo_boxes) if time.time() - self.yolo_updated < 0.55 else []
                for x1, y1, x2, y2, cls_name, confidence in detections:
                    color = (80, 235, 120) if cls_name in {"bottle", "cup"} else (60, 210, 255)
                    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                    cv2.putText(frame, f"{cls_name} {confidence:.0%}",
                                (x1, max(18, y1 - 6)), cv2.FONT_HERSHEY_SIMPLEX,
                                .48, color, 2, cv2.LINE_AA)

                i += 1
                dt = now - last
                last = now
                fps = fps * 0.9 + (1 / dt if dt > 0 else 0) * 0.1
                small = cv2.cvtColor(cv2.resize(frame, (210, 158)), cv2.COLOR_BGR2RGB)
                with self.lock:
                    # Không làm mất các sự kiện một lần nếu game chưa kịp poll.
                    for key in ("jump", "r_swipe"):
                        st[key] = st[key] or bool(continuous and self.state.get(key, False))
                    st['stick']['jump'] |= bool(continuous and not reset and self.state.get('stick', {}).get('jump'))
                    self.state.update(st, preview=small, fps=fps,
                                      yolo_warning=self.yolo_warning)
                frame = None
        except Exception as e:
            self.failed_reason = f"Lỗi xử lý webcam/MediaPipe: {e}"
            with self.lock:
                self.state["camera_error"] = self.failed_reason
        finally:
            try:
                self.hands.close()
            except Exception:
                pass

    def _yolo_loop(self):
        cv2 = self.cv2
        while self.running:
            if not self.yolo_event.wait(.15):
                continue
            self.yolo_event.clear()
            with self.lock:
                frame = self.yolo_frame
                self.yolo_frame = None
            if frame is None or self.yolo is None:
                continue
            try:
                wanted = YOLO_TARGET_CLASSES
                names = self.yolo.names
                class_ids = [idx for idx, name in names.items() if str(name).lower() in wanted]
                result = self.yolo(frame, verbose=False, conf=0.25, imgsz=448,
                                   classes=class_ids, max_det=10)[0]
                names = result.names
                detections = []
                for box in getattr(result, "boxes", ()) or ():
                    cls_id = int(box.cls.item())
                    cls_name = str(names[cls_id]).lower().strip()
                    confidence = float(box.conf.item()) if getattr(box, "conf", None) is not None else 0.0
                    min_conf = YOLO_MIN_CONFIDENCE.get(cls_name, .40)
                    if confidence < min_conf:
                        continue
                    coords = [int(v) for v in box.xyxy[0].tolist()]
                    detections.append((*coords, cls_name, confidence))
                stamp = time.time()
                present = {d[4] for d in detections}
                with self.lock:
                    stable = stable_yolo_labels(present, self.yolo_history)
                    for name in stable:
                        self.seen[name] = stamp
                    self.yolo_boxes = [d for d in detections if d[4] in stable]
                    self.yolo_updated = stamp
            except Exception as e:
                self.yolo_warning = f"YOLO tạm dừng: {e}"
                print("[!]", self.yolo_warning)
                self.yolo = None
                with self.lock:
                    self.yolo_boxes.clear()
                    self.yolo_updated = 0.0
                    self.yolo_history.clear()
                break

    def poll(self, events):
        now = time.time()
        with self.lock:
            s = dict(self.state)
            if 'stick' in s:
                s['stick'] = dict(s['stick'])
                self.state['stick']['jump'] = False
            y = s.get("wrist_y", .5)
            s["fly"] = -1 if y < .40 else 1 if y > .60 else 0
            self.state["jump"] = self.state["r_swipe"] = False
            stale = time.monotonic() - s.get("captured_at", -1) >= .20 or s.get("camera_error")
            s["warning"] = ("Mất tín hiệu webcam" if stale else
                            ("Đưa cả hai tay vào khung" if getattr(self, 'hand_mode', 'two') == 'two'
                             else "Đưa một bàn tay vào khung") if not (s["has_L"] and s["has_R"]) else "")
            if s["warning"]:
                # Hand tracking and ObjectDetect are independent. Keep recent
                # object detections when a bottle/phone hides a hand landmark;
                # the normal 0.9 s expiry below prevents stale pickups.
                s.update(move=0, fly=0, jump=False, aim_vec=None, lg="NONE", rg="NONE",
                         fingers=-1, both_fists=False, r_swipe=False)
            seen = dict(self.seen)
        s["objects"] = {name for name, stamp in seen.items() if now - stamp < 0.45}
        s["aim_mouse"] = None
        return s

    def close(self):
        self.running = False
        if getattr(self, "yolo_event", None):
            self.yolo_event.set()
        if getattr(self, "yolo_thread", None) and self.yolo_thread.is_alive():
            self.yolo_thread.join(timeout=1.0)
        if getattr(self, "thread", None) and self.thread.is_alive():
            self.thread.join(timeout=1.0)
        try:
            self.cap.release()
        except Exception:
            pass


class MouseInput:
    name = "CHUỘT/PHÍM"

    def __init__(self, keyboard_only=False):
        self.keyboard_only = keyboard_only
        if keyboard_only:
            self.name = 'BÀN PHÍM'
        self.pj = self.pq = False
        self.last_mouse = None
        self.mouse_active_until = 0.0

    def recalibrate(self): pass

    def poll(self, events):
        k = pygame.key.get_pressed()
        mbtn = not self.keyboard_only and pygame.mouse.get_pressed()[0]
        mpos = pygame.mouse.get_pos()
        now = time.monotonic()
        if self.last_mouse is None:
            self.last_mouse = mpos
        elif abs(mpos[0] - self.last_mouse[0]) + abs(mpos[1] - self.last_mouse[1]) > 4:
            self.last_mouse = mpos
            self.mouse_active_until = now + 0.65
        if mbtn:
            self.mouse_active_until = now + 0.65
        # Support BOTH HUD keyboard hints (J/K/L/U/Shift) AND classic keys (Mouse/F/X/R/Q)
        rg = (
            "GUN" if (mbtn or k[pygame.K_j])
            else "OPEN" if (k[pygame.K_x] or k[pygame.K_l])
            else "V" if (k[pygame.K_r] or k[pygame.K_u])
            else "FIST" if (k[pygame.K_f] or k[pygame.K_k])
            else "PINCH" if k[pygame.K_e]
            else "NONE"
        )
        j = bool(k[pygame.K_w] or k[pygame.K_SPACE] or k[pygame.K_UP])
        q = bool(k[pygame.K_q] or k[pygame.K_LSHIFT] or k[pygame.K_RSHIFT])
        move = (int(k[pygame.K_d] or k[pygame.K_RIGHT]) - int(k[pygame.K_a] or k[pygame.K_LEFT]))
        fly = (-1 if (k[pygame.K_w] or k[pygame.K_UP]) else 1 if (k[pygame.K_s] or k[pygame.K_DOWN]) else 0)
        fingers = next((n for n, key in enumerate((pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5, pygame.K_6), 1) if k[key]), -1)
        # Only aim toward mouse when mouse is actively moved/clicked; prevents walking backwards when cursor sits left!
        aim_mouse = mpos if not self.keyboard_only and now < self.mouse_active_until else None
        s = dict(has_L=True, has_R=True, move=move,
                 fly=fly, jump=j and not self.pj, aim_vec=None,
                 rg=rg, lg="NONE", fingers=fingers, r_swipe=q and not self.pq, both_fists=False, preview=None,
                 fps=0.0, calib=False, aim_mouse=aim_mouse,
                 objects=({"bottle"} if k[pygame.K_o] else set()) | ({"book"} if k[pygame.K_b] else set())
                 | ({"cell phone"} if (k[pygame.K_F8]) else set()))
        self.pj, self.pq = j, q
        return s

    def close(self): pass


# =============================================================================
# 3. THỰC THỂ GAME
# =============================================================================
class Player:
    def __init__(self):
        self.x, self.y, self.vx, self.vy, self.face, self.on_ground = 120.0, float(GROUND_Y), 0.0, 0.0, 1, True
        self.hp, self.form, self.form_t, self.energy = 100.0, "human", 0.0, 0.0
        self.inv = 0.0
        self.cd = dict(shoot=0, melee=0, special=0, dash=0)
        self.guard, self.guard_left, self.guard_lock = None, 2.5, False
        self.dash_t, self.dash_kind, self.dash_hit = 0.0, None, set()
        self.charge, self.rampage, self.anim, self.moving = 0.0, 0.0, 0.0, False
        self.aim = (1.0, 0.0)
        self.coyote_t, self.jump_buf_t = 0.0, 0.0

    @property
    def size(self):
        w, h = FORMS[self.form]["size"]
        k = 1.4 if self.rampage > 0 else 1
        return int(w * k), int(h * k)

    def rect(self):
        w, h = self.size
        return pygame.Rect(int(self.x - w / 2), int(self.y - h), w, h)


class Enemy:
    def __init__(self, kind, x):
        sp = ESPEC[kind]
        self.kind, self.x, self.w, self.h = kind, float(x), sp["w"], sp["h"]
        self.hp = self.max = sp["hp"]
        self.spd, self.col, self.en = sp["spd"], sp["col"], sp["en"]
        self.y = 200.0 if kind == "flyer" else float(GROUND_Y)
        self.face, self.state, self.t = -1, "patrol", random.random() * 3
        self.cd, self.freeze, self.burn, self.btick, self.flash = random.uniform(.5, 1.5), 0.0, 0.0, 0.0, 0.0
        self.pdir = random.choice((-1, 1))
        self.sumt, self.lunge, self.cd2, self.phase = 5.0, 0.0, 4.0, 1
        self.uid = f"{kind}_{int(x)}_{id(self)}"
        self.dx, self.telegraph, self.anim_state = 0.0, 0.0, "idle"

    def rect(self):
        return pygame.Rect(int(self.x - self.w / 2), int(self.y - self.h), self.w, self.h)

    def shoot(self, g, spread=0.0, speed=300, dmg=8, r=7, col=(255, 90, 160)):
        p = g.p
        ox, oy = self.x, self.y - self.h * 0.6
        a = math.atan2((p.y - p.size[1] * .5) - oy, p.x - ox) + spread
        g.ebullets.append(dict(x=ox, y=oy, vx=math.cos(a) * speed, vy=math.sin(a) * speed, dmg=dmg, r=r, col=col, life=4))

    def _attack(self, dt, g):
        # Schedule one contact per clip. The action pose starts on this tick,
        # so its first update must count toward the release time as well.
        k, p = self.kind, g.p
        clip = COMBAT_CLIPS[k + '/attack']
        if self.anim_state != 'attack' or not getattr(self, 'windup', 0):
            self.anim_state = 'attack'
            self.windup = clip['event_frame'] / clip['fps']
            self.windup_total = self.windup
            self.attack_face = self.face
            self.cd = {'brute': 1.7, 'flyer': 2, 'boss': 2.4 if self.phase == 1 else 1.75}.get(k, 1.95)
        self.face = self.attack_face
        self.windup -= dt
        if self.windup > 1e-9:
            return
        self.windup = 0.0
        if k == 'brute':
            # Crossing behind the brute or jumping during the wind-up avoids the slam.
            strike = self.rect().move(self.face * 28, 0).inflate(36, 0)
            if strike.colliderect(p.rect()):
                g.hurt_player(14)
            g.burst(strike.centerx, self.y, self.col, 12, 120)
        elif k == 'boss':
            for a in (-.25, 0, .25):
                self.shoot(g, a, 290, 9, 10, (140, 255, 90))
        elif k == 'flyer':
            self.shoot(g, speed=260)
        else:
            self.shoot(g, speed=250, dmg=7)
        g.audio.play_enemy_attack(k)

    def update(self, dt, g):
        p, k = g.p, self.kind
        prev_x = self.x
        self.flash = max(0, self.flash - dt)
        self.cd -= dt
        self.t += dt
        if self.burn > 0:
            self.burn -= dt
            self.btick += dt
            if self.btick >= .5 - 1e-9:
                self.btick -= .5
                g.damage_enemy(self, 1)
            if self.hp <= 0:
                return
        if self.freeze > 0:
            self.freeze = max(0, self.freeze - dt)
            if getattr(self, 'windup', 0):
                self.windup = 0.0
                self.anim_state = 'idle'
            self.dx = 0.0
            return
        if g.practice_mode:
            # Stationary practice targets still process burns, freeze and incoming hits.
            if getattr(self, 'windup', 0):
                self.dx = 0.0
                self._attack(dt, g)
                return
            if self.lunge <= 0:
                self.face = 1 if p.x > self.x else -1
            self.phase = 2 if k == 'boss' and self.hp <= self.max / 2 else 1
            if self.lunge > 0:
                self.anim_state = 'lunge'
                self.x += self.face * 430 * min(dt, self.lunge)
                self.lunge = max(0, self.lunge - dt)
            elif g.preview == 'emove':
                self.x += self.face * self.spd * dt
            self.x = clamp(self.x, self.w / 2, W - self.w / 2)
            self.dx = self.x - prev_x
            return
        dx = p.x - self.x
        dist = abs(dx)
        if not (self.lunge > 0 or self.telegraph > 0):
            self.face = 1 if dx > 0 else -1
        if getattr(self, 'windup', 0):
            self.dx = 0.0
            self._attack(dt, g)
            return
        if k == "flyer":
            self.y = 200 + math.sin(self.t * 2) * 40
            if dist < 520:
                self.x += self.face * self.spd * dt * (1 if dist > 140 else -0.5)
                if dist < 340 and self.cd <= 0:
                    self._attack(dt, g)
            else:
                self.x += self.pdir * self.spd * .4 * dt
                if int(self.t / 3) % 2: self.pdir = -1
        elif k == "boss":
            if self.phase == 1 and self.hp <= self.max / 2:
                self.phase = 2
                self.cd2 = 1.35
                self.cd = max(self.cd, 1.35)
            spd = self.spd * (1.6 if self.phase == 2 else 1)
            if self.lunge > 0:
                self.x += self.face * 430 * min(dt, self.lunge)
                self.lunge = max(0, self.lunge - dt)
                self.anim_state = "lunge"
                if self.lunge <= 1e-9:
                    self.lunge = 0
                    self.recovery = .55
                    self.cd = max(self.cd, .75)
                    g.reveal_until = max(g.reveal_until, g.t + 1.5)
            elif getattr(self, 'recovery', 0) > 0:
                self.recovery -= dt
                self.anim_state = 'idle'
            elif self.telegraph > 0:
                self.telegraph -= dt
                if self.telegraph <= 1e-9:
                    self.lunge, self.cd2, self.telegraph = .5, 4.0, 0.0
            else:
                if dist > 240:
                    self.x += self.face * spd * dt
                elif dist < 150:
                    # Break contact after a charge instead of pinning a player at a wall.
                    self.x -= self.face * spd * 1.8 * dt
                if self.phase == 2:
                    self.cd2 -= dt
                if self.phase == 2 and self.cd2 <= 0 and dist < 520:
                    self.telegraph = .80
                    g.audio.play_enemy_attack('boss', 'lunge')
                    g.sound_caption, g.caption_time = 'Hoàng hậu sắp lao tới!', .8
                elif self.cd <= 0 and (self.phase == 1 or self.cd2 > .65 or dist >= 520):
                    self._attack(dt, g)
            self.x = clamp(self.x, ARENA_L + 120, LEVEL_W - 90)
            self.sumt -= dt
            if self.sumt <= 0 and not (self.telegraph or self.lunge or getattr(self, 'windup', 0)):
                campaign = g.v41_mode and not g.practice_mode
                if hasattr(g, "story") and g.story.block_summon():
                    g.say("An đã gây nhiễu! Đợt gọi lính đầu bị chặn!", 2.5)
                    if hasattr(g, "audio"): g.audio.play_sfx("ui_click")
                elif sum(1 for e in g.enemies if e.kind == "walker" and e.hp > 0
                         and (not campaign or g.zones.contains(g, e.x))) < (4 if campaign else 3):
                    g.enemies.append(Enemy("walker", self.x - self.face * 60))
                    self.anim_state = "summon"
                    g.audio.play_enemy_attack('boss', 'summon')
                self.sumt = 5.7 if campaign else 8.0
        else:
            near = dist < 420 and abs(p.y - self.y) < 200
            in_reach = dist < (65 if k == 'brute' else 340)
            self.state = ("attack" if in_reach else "chase") if near else "patrol"
            if self.state == "patrol":
                self.pdir = 1 if int(self.t / 2.5) % 2 == 0 else -1
                step = self.pdir * self.spd * .5 * dt
            elif self.state == "chase":
                step = self.face * self.spd * (2 if k == "brute" else 1) * dt
            else:
                step = 0
                if self.cd <= 0:
                    self._attack(dt, g)
            if step and g.level.ground_at(self.x + step + math.copysign(14, step)):
                self.x += step
        self.dx = self.x - prev_x


# =============================================================================
# 4. HÌNH VẼ NHÂN VẬT (placeholder bằng hình khối) – chiều cao chuẩn 100px
# =============================================================================
def _arm(S, sx, sy, aim, col, hand_col, w=8, ln=30):
    ex, ey = sx + aim[0] * ln, sy + aim[1] * ln
    pygame.draw.line(S, col, (sx, sy), (ex, ey), w)
    pygame.draw.circle(S, hand_col, (int(ex), int(ey)), w // 2 + 2)
    return ex, ey


def d_human(S, cx, fy, t, mv, aim):
    sw = math.sin(t * 14) * 10 if mv else 0
    for sgn in (-1, 1):
        lx = cx + sgn * 8 + sgn * sw * .5
        pygame.draw.rect(S, (50, 55, 80), (lx - 6, fy - 38, 12, 34))
        pygame.draw.rect(S, (240, 240, 240), (lx - 8, fy - 8, 18, 8), border_radius=3)
        pygame.draw.rect(S, (90, 210, 120), (lx - 8, fy - 3, 18, 3))
    pygame.draw.rect(S, (235, 235, 235), (cx - 17, fy - 74, 34, 38), border_radius=5)
    pygame.draw.rect(S, (30, 30, 36), (cx - 17, fy - 74, 34, 8), border_radius=4)
    pygame.draw.rect(S, (90, 210, 120), (cx - 17, fy - 58, 34, 6))
    pygame.draw.circle(S, (245, 205, 165), (cx, fy - 86), 14)
    pygame.draw.ellipse(S, (90, 55, 30), (cx - 15, fy - 102, 30, 16))
    pygame.draw.circle(S, (20, 20, 30), (cx + 5, fy - 86), 2)
    ex, ey = _arm(S, cx, fy - 66, aim, (235, 235, 235), (245, 205, 165))
    pygame.draw.circle(S, (150, 255, 170), (int(ex - aim[0] * 8), int(ey - aim[1] * 8)), 5)   # Omnitrix
    pygame.draw.circle(S, (30, 70, 40), (int(ex - aim[0] * 8), int(ey - aim[1] * 8)), 2)


def d_swampfire(S, cx, fy, t, mv, aim):
    sw = math.sin(t * 14) * 10 if mv else 0
    for sgn in (-1, 1):
        lx = cx + sgn * 9 + sgn * sw * .5
        pygame.draw.rect(S, (200, 90, 30), (lx - 7, fy - 40, 14, 40))
    pygame.draw.ellipse(S, (210, 100, 40), (cx - 20, fy - 80, 40, 46))
    for ox, oy in ((-10, -64), (8, -50), (-2, -42)):
        pygame.draw.ellipse(S, (50, 170, 70), (cx + ox - 6, fy + oy - 4, 12, 8))
    pygame.draw.circle(S, (210, 100, 40), (cx, fy - 88), 13)
    for i in range(5):
        h = 24 + math.sin(t * 11 + i * 1.7) * 9
        x0 = cx - 12 + i * 6
        pygame.draw.polygon(S, (255, 150, 30), [(x0 - 5, fy - 94), (x0 + 5, fy - 94), (x0, fy - 94 - h)])
        pygame.draw.polygon(S, (255, 230, 110), [(x0 - 2, fy - 94), (x0 + 2, fy - 94), (x0, fy - 94 - h * .55)])
    pygame.draw.circle(S, (255, 240, 120), (cx + 5, fy - 88), 3)
    _arm(S, cx, fy - 68, aim, (200, 90, 30), (255, 190, 60), 10)


def d_humungousaur(S, cx, fy, t, mv, aim):
    sw = math.sin(t * 10) * 7 if mv else 0
    pygame.draw.polygon(S, (230, 110, 50), [(cx - 20, fy - 50), (cx - 80, fy - 18 + math.sin(t * 4) * 4), (cx - 20, fy - 28)])
    for sgn in (-1, 1):
        lx = cx + sgn * 14 + sgn * sw * .5
        pygame.draw.rect(S, (225, 105, 45), (lx - 12, fy - 36, 24, 36), border_radius=4)
        pygame.draw.rect(S, (250, 240, 220), (lx - 14, fy - 8, 28, 8), border_radius=3)
    pygame.draw.ellipse(S, (230, 110, 50), (cx - 36, fy - 96, 72, 66))
    pygame.draw.ellipse(S, (248, 238, 215), (cx - 20, fy - 84, 42, 46))
    for i in range(4):
        pygame.draw.polygon(S, (250, 245, 235), [(cx - 32 + i * 9, fy - 78 - i * 4), (cx - 24 + i * 9, fy - 94 - i * 5), (cx - 17 + i * 9, fy - 82 - i * 4)])
    pygame.draw.ellipse(S, (230, 110, 50), (cx - 8, fy - 118, 46, 28))
    pygame.draw.circle(S, (255, 255, 255), (cx + 22, fy - 108), 4)
    pygame.draw.circle(S, (20, 20, 20), (cx + 23, fy - 108), 2)
    for i in range(3):
        pygame.draw.polygon(S, (255, 255, 255), [(cx + 24 + i * 5, fy - 98), (cx + 28 + i * 5, fy - 98), (cx + 26 + i * 5, fy - 93)])
    _arm(S, cx + 6, fy - 66, aim, (225, 105, 45), (250, 240, 220), 14, 30)


def d_bigchill(S, cx, fy, t, mv, aim):
    fy -= 14 + math.sin(t * 5) * 4
    sp = .55 + .45 * math.sin(t * 9)
    wing = pygame.Surface((240, 170), pygame.SRCALPHA)
    for sgn in (-1, 1):
        pts = [(cx, fy - 70), (cx + sgn * 82, fy - 70 - 56 * sp), (cx + sgn * 62, fy - 30), (cx + sgn * 20, fy - 40)]
        pygame.draw.polygon(wing, (150, 205, 255, 140), pts)
        pygame.draw.polygon(wing, (230, 245, 255, 220), pts, 2)
    S.blit(wing, (0, 0))
    pygame.draw.polygon(S, (60, 90, 170), [(cx - 9, fy - 40), (cx, fy + 6 + math.sin(t * 6) * 4), (cx + 9, fy - 40)])
    pygame.draw.ellipse(S, (35, 60, 125), (cx - 13, fy - 92, 26, 56))
    pygame.draw.ellipse(S, (235, 245, 255), (cx - 10, fy - 106, 20, 24))
    pygame.draw.circle(S, (30, 60, 140), (cx - 3, fy - 98), 3)
    pygame.draw.circle(S, (30, 60, 140), (cx + 5, fy - 98), 3)
    _arm(S, cx, fy - 76, aim, (35, 60, 125), (200, 235, 255), 7, 26)


def d_feedback(S, cx, fy, t, mv, aim):
    sw = math.sin(t * 14) * 10 if mv else 0
    for sgn in (-1, 1):
        lx = cx + sgn * 8 + sgn * sw * .5
        pygame.draw.rect(S, (25, 25, 32), (lx - 6, fy - 40, 12, 40))
        pygame.draw.line(S, (60, 255, 120), (lx, fy - 38), (lx, fy - 4), 2)
    pygame.draw.ellipse(S, (22, 22, 28), (cx - 17, fy - 76, 34, 42))
    for k in range(3):
        pygame.draw.line(S, (60, 255, 120), (cx - 14, fy - 66 + k * 9), (cx + 14, fy - 66 + k * 9), 2)
    pygame.draw.circle(S, (22, 22, 28), (cx, fy - 88), 13)
    pygame.draw.rect(S, (60, 255, 120), (cx - 8, fy - 90, 16, 4))
    for sgn in (-1, 1):
        tx, ty = cx + sgn * 18, fy - 112
        pygame.draw.line(S, (30, 30, 36), (cx + sgn * 6, fy - 98), (tx, ty), 3)
        if int(t * 30) % 2:
            pygame.draw.circle(S, (255, 255, 90), (tx, ty), 4)
    for _ in range(3):
        a = random.random() * 6.28
        pygame.draw.line(S, (255, 255, 120), (cx, fy - 60), (cx + math.cos(a) * 34, fy - 60 + math.sin(a) * 34), 1)
    _arm(S, cx, fy - 68, aim, (22, 22, 28), (60, 255, 120), 8, 28)


def d_waybig(S, cx, fy, t, mv, aim):
    sw = math.sin(t * 8) * 5 if mv else 0
    for sgn in (-1, 1):
        lx = cx + sgn * 16 + sgn * sw * .5
        pygame.draw.rect(S, (235, 235, 245), (lx - 12, fy - 36, 24, 36))
        pygame.draw.rect(S, (50, 50, 60), (lx - 13, fy - 12, 26, 12))
    pygame.draw.rect(S, (235, 235, 245), (cx - 30, fy - 82, 60, 50), border_radius=6)
    for k in range(3):
        pygame.draw.rect(S, (50, 50, 60), (cx - 30, fy - 78 + k * 14, 60, 5))
    pygame.draw.rect(S, (30, 30, 36), (cx - 30, fy - 40, 60, 8))
    pygame.draw.ellipse(S, (235, 235, 245), (cx - 16, fy - 106, 32, 30))
    pygame.draw.circle(S, (255, 140, 40), (cx - 5, fy - 92), 3)
    pygame.draw.circle(S, (255, 140, 40), (cx + 6, fy - 92), 3)
    _arm(S, cx + 14, fy - 76, aim, (235, 235, 245), (50, 50, 60), 16, 32)


def d_alienx(S, cx, fy, t, mv, aim):
    for i in range(7):
        a = t * 2 + i * 0.9
        pygame.draw.circle(S, (255, 255, 255) if i % 2 else (255, 70, 90), (int(cx + math.cos(a) * 52), int(fy - 56 + math.sin(a) * 50)), 3)
    pygame.draw.circle(S, (255, 60, 90), (cx, fy - 56), 58, 1)
    sw = math.sin(t * 14) * 8 if mv else 0
    pygame.draw.polygon(S, (120, 20, 40), [(cx - 14, fy - 74), (cx - 36, fy - 12 + math.sin(t * 5) * 4), (cx + 6, fy - 40)])
    for sgn in (-1, 1):
        lx = cx + sgn * 8 + sgn * sw * .5
        pygame.draw.rect(S, (15, 15, 20), (lx - 6, fy - 38, 12, 38))
    pygame.draw.rect(S, (15, 15, 20), (cx - 16, fy - 76, 32, 40), border_radius=5)
    pygame.draw.rect(S, (220, 40, 60), (cx - 16, fy - 52, 32, 7))
    pygame.draw.circle(S, (15, 15, 20), (cx, fy - 88), 14)
    pygame.draw.polygon(S, (15, 15, 20), [(cx - 12, fy - 98), (cx, fy - 118), (cx + 12, fy - 98)])
    pygame.draw.circle(S, (255, 60, 80), (cx - 5, fy - 88), 3)
    pygame.draw.circle(S, (255, 60, 80), (cx + 6, fy - 88), 3)
    _arm(S, cx, fy - 68, aim, (15, 15, 20), (255, 70, 90), 8, 28)


DRAW = dict(human=d_human, swampfire=d_swampfire, humungousaur=d_humungousaur, bigchill=d_bigchill,
            feedback=d_feedback, waybig=d_waybig, alienx=d_alienx)


def make_sprite(form, t, moving, aim_local, height, face):
    S = pygame.Surface((240, 170), pygame.SRCALPHA)
    DRAW[form](S, 120, 160, t, moving, aim_local)
    k = height / 100.0
    S = pygame.transform.smoothscale(S, (int(240 * k), int(170 * k)))
    if face < 0:
        S = pygame.transform.flip(S, True, False)
    return S, 160 * k


SPRITE_CHARACTER = {"human":"ben", "swampfire":"golem", "humungousaur":"golem",
                    "bigchill":"ghost", "feedback":"crystal", "waybig":"demon", "alienx":"hunter"}
# Explicit clip selections from the user's sprite pack. Frames with baked-in
# captions, stray limbs or composition notes are deliberately left unused.
SPRITE_PACK_CLIPS = {
    "swampfire": {
        "idle": [f"swampfire_idle_{i:02d}.png" for i in range(1, 9)],
        "run": [f"swampfire_running_{i:02d}.png" for i in range(1, 6)],
        "attack": [f"swampfire_fire_attack_{i:02d}.png" for i in range(1, 5)],
        "shoot": [f"swampfire_fireball_attack_{i:02d}.png" for i in range(1, 5)],
        "skill": [f"swampfire_vine_skill_{i:02d}.png" for i in range(1, 5)],
    },
    "humungousaur": {
        "idle": ["humungousaur_heavy_walk_01.png"],
        "run": [f"humungousaur_charging_running_{i:02d}.png" for i in range(1, 6)],
        "attack": [f"humungousaur_seismic_punch_{i:02d}.png" for i in (1, 2, 3, 6)],
        "skill": [f"humungousaur_ground_slam_sonic_clap_{i:02d}.png" for i in range(1, 6)],
    },
    "bigchill": {
        "idle": ["big_chill_gliding_pose_01.png"],
        "run": [f"big_chill_flying_swooping_{i:02d}.png" for i in (2, 3, 4)],
        "attack": [f"big_chill_flying_swooping_{i:02d}.png" for i in (2, 3, 4)],
        "shoot": [f"big_chill_ice_shard_attack_{i:02d}.png" for i in range(1, 5)],
        "skill": ["big_chill_ice_breath_pose_01.png"],
    },
    "feedback": {
        "idle": ["feedback_agile_pose_01.png"],
        "run": [f"feedback_running_sprint_{i:02d}.png" for i in range(1, 6)],
        "attack": [f"feedback_electric_whip_tail_{i:02d}.png" for i in range(1, 5)],
        "shoot": ["feedback_electric_blast_pose_01.png"],
        "skill": [f"feedback_overcharge_blast_{i:02d}.png" for i in range(1, 6)],
    },
    "waybig": {
        "idle": ["way_big_giant_walking_01.png"],
        "run": [f"way_big_giant_walking_{i:02d}.png" for i in range(1, 7)],
        "attack": [f"way_big_giant_walk_stomp_{i:02d}.png" for i in range(1, 6)],
        "shoot": [f"way_big_cosmic_ray_attack_{i:02d}.png" for i in range(3, 7)],
        "skill": [f"way_big_cosmic_charge_{i:02d}.png" for i in range(1, 5)],
    },
}
SPRITE_PACK_DIR = {"bigchill": "big_chill", "waybig": "way_big"}
SPRITE_FRAME_COUNTS = {"idle":6, "run":8, "attack":8, "shoot":8, "skill":12}
SPRITE_CACHE = {}
SPRITE_RENDER_CACHE = {}

def load_animation_frames(form, action):
    if action == "shoot" and action not in SPRITE_PACK_CLIPS.get(form, {}):
        action = "attack"
    packed = SPRITE_PACK_CLIPS.get(form, {}).get(action)
    character = SPRITE_CHARACTER.get(form)
    if packed:
        key = ("pack_" + form, action)
        folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "characters", "pack_v3",
                              SPRITE_PACK_DIR.get(form, form))
        paths = [os.path.join(folder, name) for name in packed]
    else:
        if not character: return []
        key = (character, action)
        folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "characters", character)
        paths = [os.path.join(folder, f"{action}_{i:02d}.png")
                 for i in range(SPRITE_FRAME_COUNTS[action])]
    if key in SPRITE_CACHE: return SPRITE_CACHE[key]
    frames = []
    for path in paths:
        try: frames.append(pygame.image.load(path).convert_alpha())
        except (pygame.error, OSError):
            frames = []
            break
    if frames:
        count = SPRITE_FRAME_COUNTS[action]
        # Locomotion keeps the authored cadence. Repeating 3–6 source poses to
        # fill an eight-pose gameplay clock made several run cycles visibly hitch.
        if action != "run" and len(frames) != count:
            source = frames
            frames = [source[round(i * (len(source) - 1) / max(1, count - 1))]
                      for i in range(count)]
        # Give every pose in a clip the same canvas and ground pivot. Source
        # images have slightly different crops and dimensions between frames.
        canvas_w = max(frame.get_width() for frame in frames)
        canvas_h = max(frame.get_height() for frame in frames)
        normalized = []
        for frame in frames:
            canvas = pygame.Surface((canvas_w, canvas_h), pygame.SRCALPHA, 32)
            canvas.blit(frame, ((canvas_w - frame.get_width()) // 2,
                                canvas_h - frame.get_height()))
            normalized.append(canvas)
        frames = normalized
    SPRITE_CACHE[key] = frames
    return frames

def make_animated_sprite(form, action, t, height, face, index=None):
    frames = load_animation_frames(form, action)
    if not frames: return None
    target_h = max(24, int(height * 1.35))
    facing = -1 if face < 0 else 1
    cache_key = (form, action, target_h, facing)
    scaled = SPRITE_RENDER_CACHE.get(cache_key)
    if scaled is None:
        scaled_frames = []
        for frame in frames:
            target_w = max(20, int(frame.get_width() * target_h / frame.get_height()))
            sprite = pygame.transform.smoothscale(frame, (target_w, target_h))
            if facing < 0: sprite = pygame.transform.flip(sprite, True, False)
            scaled_frames.append(sprite)
        scaled = tuple(scaled_frames)
        SPRITE_RENDER_CACHE[cache_key] = scaled
    if index is None:
        fps = len(frames) / 0.58 if action == "run" else {"idle":7, "run":12, "attack":18, "shoot":18, "skill":15}[action]
        frame_index = int(t * fps) % len(frames)
    else:
        timeline_count = SPRITE_FRAME_COUNTS[action]
        frame_index = round(clamp(index, 0, timeline_count - 1) * (len(frames) - 1) /
                            max(1, timeline_count - 1))
    return scaled[frame_index], target_h * 0.91


# =============================================================================
# 5. MÀN CHƠI
# =============================================================================
class Level:
    def __init__(self):
        self.ground = [pygame.Rect(a, GROUND_Y, b - a, 120) for a, b in GROUND_SEGS]
        self.platforms = [pygame.Rect(x, y, w, 12) for x, y, w in PLATFORMS]
        self.gate_open, self.boss_active = False, False

    def solids(self):
        s = list(self.ground)
        if not self.gate_open:
            s.append(pygame.Rect(GATE_X, GROUND_Y - 170, 26, 170))
        if self.boss_active:
            s.append(pygame.Rect(ARENA_L - 26, 0, 26, GROUND_Y))
        return s

    def ground_at(self, x):
        return any(a <= x <= b for a, b in GROUND_SEGS)


# =============================================================================
# 6. GAME
# =============================================================================
class Game:
    def __init__(self, screen, inp, *, v41_mode=False, practice_mode=False, save_path=None):
        self.screen, self.inp = screen, inp
        self.v41_mode = v41_mode
        self.practice_mode = practice_mode
        names = "tahoma,segoeui,dejavusans,arial,freesans"
        self.f_s = pygame.font.SysFont(names, 15)
        self.f_m = pygame.font.SysFont(names, 20, bold=True)
        self.f_l = pygame.font.SysFont(names, 44, bold=True)
        self.f_xl = pygame.font.SysFont(names, 64, bold=True)
        self.stars = [(random.randrange(W), random.randrange(H), random.random()) for _ in range(80)]
        self.mode, self.hold_start = "menu", 0.0
        self.quit_requested = False
        self.paused, self.pause_key_down = False, False
        self.v41_screen = "start" if v41_mode else "lobby"
        self.sprites = SpriteEngine()
        self.hand_profile = HandProfile()
        # New players can use OK at a station as well as the original pinch.
        # Explicitly saved profiles always take precedence.
        if not self.hand_profile.path.exists():
            self.hand_profile.toggle_shared()
            self.hand_profile._live = self.hand_profile.draft.copy()
        self.hand_editor = False
        self.hand_feedback = ''
        self.world_renderer = WorldRenderer()
        self.ui = UIManager()
        self.audio = AudioManager()
        self.save_mgr = SaveManager(path=save_path, practice_mode=practice_mode or not v41_mode)
        self.input_ctrl = InputController()
        self.hand_latches = {}
        self.control_status = 'Đang dùng ' + inp.name.lower()
        self.camera_lock = threading.Lock()
        self.camera_request = self.camera_result = None
        self.camera_yolo = False
        self.camera_id = self.save_mgr.get_settings()['camera_id']
        self.intro_elapsed = 0.0
        self.settings_return = None
        self.audio.apply_settings(self.save_mgr.get_settings())
        self.debug_collision = bool(self.save_mgr.get_settings().get("debug_collision", False))
        self.show_journal = False
        self.profile_form = "human"
        self.practice_enemy_kind = "walker"
        self.ui_click_held = False
        self.hud_guard = False
        self.reset()

    def reset(self, *, chapter_start=0, keep_story=False):
        self.hud_guard = False
        self.t = 0.0
        self.hold_start = 0.0
        self.anim_action, self.anim_action_t = "idle", 0.0
        self.action_duration = 0.0
        self.pending_melee = None
        self.show_journal = False
        self.journal_page = 0
        self.hands_practice = False
        self.practice_tools = False
        self.practice_tried = set()
        self.practice_speed = 1.0
        self.practice_respawn = self.practice_guard = self.preview_t = 0.0
        self.practice_move = 1
        self.practice_queued = self.preview = None
        self.p, self.level = Player(), Level()
        campaign = self.v41_mode and not self.practice_mode
        self.patrols = Patrols(SPAWNS + (EXTRA_SPAWNS if campaign else []),
                               self.save_mgr.get_settings()['difficulty'])
        self.enemies = [Enemy(k, x) for k, x in self.patrols.spawns]
        for enemy, (kind, x) in zip(self.enemies, self.patrols.spawns):
            enemy.spawn_key = f'{kind}@{x}'
        self.repair = self.relay = self.memory = self.extension = None
        self.queen = None
        self.zones = zones.Zones()
        self.lamp_used = False
        self.checkpoint_note = ''
        self.checkpoint_timer = self.lamp_flash = 0.
        self.contact_id = None
        self.sound_caption, self.caption_time = '', 0.
        self.thought_collapsed, self.last_gesture = False, None
        self.cooldown_form = self.release_cue = self.finisher = None
        self.last_hit_cue = -1.
        self.gesture_notice, self.notice_time = '', 0.
        self.dead_enemies = []
        self.pshots, self.ebullets, self.orbs, self.parts, self.arcs = [], [], [], [], []
        if not keep_story or not hasattr(self, "story"):
            self.story = Story()
        self.crew = list(self.story.crew)
        self.followers = [CREW_X[i] for i, ok in enumerate(self.crew) if ok]
        self.cam, self.shake, self.flash, self.flash_col = 0.0, 0.0, 0.0, (255, 255, 255)
        self.reveal_until, self.timestop = 0.0, 0.0
        self.sel_hold, self.akx_hold, self.sel_form = 0.0, 0.0, None
        self.arm_t = self.select_t = self.select_cd = 0.0
        self.wait_release = self.victory = False
        self.gate_hold, self.gas_hold, self.mask_t = 0.0, 0.0, 0.0
        self.object_heal_cd = 0.0
        self.object_latches = set()
        self.pinch_used = False
        self.trans, self.msg, self.msg_t, self.msg_big = None, "", 0.0, False
        self.prev_rg, self.chapter, self.checkpoint = "NONE", -1, 0
        self.boss, self.end_t, self.armor_warned = None, 0.0, False
        self.kills, self.score, self.pulse_r = 0, 0, 0.0
        self.paused = False
        self.story_prompt = None
        self.ending_scene = None
        self.story_pages = []
        self.radio_lines = []
        self.radio_speaker = "BỘ ĐÀM • TIẾNG GÕ THỨ TƯ"
        self.radio_t = 0.0
        self.knock_pattern = []
        self.knock_flash = 0.0
        self.jammer_cd = 0.0
        self.scan_pulse_t = 0.0
        self.last_damage_cause = "contact"
        self.sprites.clear_actors()
        self.sprites.ensure_actor("player", "human", "idle", 1)
        if chapter_start > 0 and chapter_start < len(CHECKPOINTS):
            self.p.x = float(CHECKPOINTS[chapter_start])
            self.checkpoint = CHECKPOINTS[chapter_start]
            self.chapter = chapter_start
            self.cam = clamp(self.p.x - W * 0.4, 0, LEVEL_W - W)
        if self.practice_mode:
            self.p.energy = 100.0
            self.p.x = 310.0
            self.chapter = 0
            self.practice_spawn()
        if self.mode == 'menu':
            self.audio.play_bgm('lobby')
        else:
            self.audio.play_chapter_bgm(chapter_start)

    def practice_spawn(self):
        for enemy in self.enemies:
            self.sprites.remove_actor(enemy.uid)
        self.enemies = [Enemy(self.practice_enemy_kind, 548)]
        self.ebullets.clear()
        self.practice_respawn = 0.0

    def practice_switch(self, form):
        if form not in FORMS or (self.trans and self.trans['form'] == form):
            return
        p = self.p
        self.release_camera()
        p.vy = p.rampage = self.timestop = 0.0
        p.guard_left, p.guard_lock = 2.5, False
        p.cd = dict.fromkeys(p.cd, 0.0)
        self.anim_action_t = self.practice_guard = self.preview_t = 0.0
        self.practice_queued = self.preview = self.trans = None
        self.pshots.clear()
        self.sprites.set_action('player', p.form, 'idle', force=True)
        if form != p.form:
            self.start_transform(form)
            self.trans.update(source=p.form, dur=0.7, out=form == 'human')
        p.energy = 100.0

    def practice_action(self, action):
        p = self.p
        if action.startswith('practice_form_'):
            self.practice_switch(action.removeprefix('practice_form_'))
        elif action == 'practice_tools':
            self.practice_tools = not self.practice_tools
        elif action == 'practice_reset':
            form = self.trans['form'] if self.trans else p.form
            tried, tools, speed = self.practice_tried, self.practice_tools, self.practice_speed
            self.reset()
            self.p.form, self.p.form_t = form, FORMS[form]['dur']
            self.sprites.set_action('player', form, 'idle', force=True)
            self.practice_tried, self.practice_tools, self.practice_speed = tried, tools, speed
        elif action == 'cycle_speed':
            self.practice_speed = {1.0: 0.5, 0.5: 0.25, 0.25: 1.0}[self.practice_speed]
        elif action == 'practice_boss':
            self.practice_enemy_kind = 'boss'
            self.pshots.clear()
            self.practice_spawn()
        elif action == 'cycle_enemy':
            kinds = tuple(ESPEC)
            self.practice_enemy_kind = kinds[(kinds.index(self.practice_enemy_kind) + 1) % len(kinds)]
            self.practice_spawn()
        elif action.startswith('practice_skill_'):
            if self.trans:
                self.practice_queued = action
                return True
            i = int(action.rsplit('_', 1)[1])
            self.preview = None
            self.sprites.revive_actor('player', p.form)
            self.anim_action_t = 0.0
            p.dash_t = self.practice_guard = 0.0
            p.guard = self.pending_melee = None
            if i == 2:
                p.guard_left, p.guard_lock, self.practice_guard = 2.5, False, 1.2
            else:
                (self.do_fire, self.do_melee, None, self.do_special, self.do_dash)[i]()
        elif action == 'enemy_attack' or action.startswith('test_'):
            if action in ('test_lunge', 'test_summon') and self.practice_enemy_kind != 'boss':
                self.practice_enemy_kind = 'boss'
                self.practice_spawn()
            if not self.enemies:
                self.practice_spawn()
            e = self.enemies[0]
            e.face = 1 if p.x > e.x else -1
            if action == 'enemy_attack':
                if e.freeze <= 0 and not getattr(e, 'windup', 0) and e.lunge <= 0:
                    e._attack(0, self)
                    self.sprites.set_action(e.uid, e.kind, 'attack', face=e.face, force=True)
            elif action == 'test_edeath':
                self.damage_enemy(e, e.hp * 5, heavy=True)
            elif action == 'test_summon':
                if len(self.enemies) < 4:
                    self.enemies.append(Enemy('walker', e.x + e.face * 115))
                    self.audio.play_enemy_attack('boss', 'summon')
                e.windup = 0.0
                e.anim_state = 'summon'
            elif action == 'test_lunge':
                e.windup = 0.0
                self.audio.play_enemy_attack('boss', 'lunge')
                e.lunge = .5
            else:
                self.preview, self.preview_t = action[5:], .85
                self.practice_move = 1 if p.x < W / 2 else -1
                p.guard = self.pending_melee = None
                self.anim_action_t = self.practice_guard = 0.0
                self.sprites.set_action('player', p.form, 'idle', force=True)
                if action == 'test_jump':
                    p.vy, p.on_ground = -max(500, FORMS[p.form]['jump']), False
        else:
            return False
        return True

    def practice_tick(self, dt, s):
        p = self.p
        p.hp = p.energy = 100.0
        if self.preview:
            self.preview_t -= dt
            if self.preview_t <= 0:
                self.preview = None
                self.sprites.revive_actor('player', p.form)
            elif self.preview == 'move':
                s = dict(s, move=self.practice_move, aim_mouse=None)
            elif self.preview == 'jump' and p.form == 'bigchill':
                s = dict(s, fly=-1)
        if self.practice_guard > 0:
            self.practice_guard -= dt
            s = dict(s, rg='OPEN', has_R=True)
        if not any(e.kind == self.practice_enemy_kind and e.hp > 0 for e in self.enemies):
            self.practice_respawn -= dt
            if self.practice_respawn <= 0:
                self.practice_spawn()
        if self.practice_queued and not self.trans:
            action, self.practice_queued = self.practice_queued, None
            self.practice_action(action)
            if self.practice_guard > 0:
                s = dict(s, rg='OPEN', has_R=True)
        return s

    # ---------- V4.1 Story, Save & UI Helpers ----------
    def open_story_prompt(self, key):
        if self.story_prompt is not None:
            return
        if self.practice_mode:
            return
        if self.inp.name == 'WEBCAM' and key in (*STORY_PODS, 'power', 'gate'):
            # A prompt can auto-open before the pose has settled at the pod.
            self.hand_latches['right'] = 'pinch'
        if key == 'intro':
            self.intro_elapsed = 0.0
            self.audio.start_intro()
        if key != 'intro':
            self.audio.play_sfx('focus')
        if key == 'power':
            self.audio.play_event('power_progress')
        if key == 'gate':
            self.audio.play_event('env_alarm')
        scene = self.story.scene(key)
        self.story_prompt = dict(key=key, scene=scene, selected=0)
        self.release_camera()

    def commit_story_choice(self, index=0, skip=False):
        if not self.story_prompt:
            return None
        key = self.story_prompt["key"]
        self.story_prompt = None
        self.pinch_used = key in STORY_PODS or key in ("power", "gate")
        res = self.story.choose(key, index=index, skip=skip)
        self.audio.play_event('ui_cancel' if skip else 'ui_confirm')
        if key == 'intro':
            self.audio.stop_intro()
        if key == 'intro' and self.v41_mode:
            if self.mode == 'menu':
                previous = self.save_mgr.path
                if previous.exists() and self.save_mgr.data['campaign']['has_checkpoint']:
                    from v41_save import atomic_write_json
                    atomic_write_json(previous.with_suffix('.previous.json'), self.save_mgr.data)
                self.save_mgr.reset_campaign_run()
            self.mode, self.v41_screen = 'play', 'hud'
            self.audio.play_chapter_bgm(0)
            # Establish a safe opening checkpoint before the first encounter.
            self.chapter = 0
            self.checkpoint = CHECKPOINTS[0]
            self.save_current_checkpoint()
        # A new decision takes priority over older chatter, retained in the journal.
        self.story_pages = list(res.get('pages', []))
        self._pop_next_radio()
        if key in STORY_PODS:
            self.checkpoint = CREW_X[STORY_PODS.index(key)] - 60
        if key in STORY_PODS and res.get('rescue') is None:
            self.say(f'Khoang 0{STORY_PODS.index(key)+1} vẫn đóng. Có thể quay lại trước khi vào tổ.', 3)
            self.save_current_checkpoint()
        if res.get("rescue") is not None:
            idx = res["rescue"]
            self.audio.play_event('pod_open')
            self.crew[idx] = True
            if CREW_X[idx] not in self.followers:
                self.followers.append(CREW_X[idx])
            if self.save_mgr.claim_reward(f"rescue_{idx}"):
                self.p.hp = min(100, self.p.hp + 20)
                if self.p.form == "human":
                    self.p.energy = min(100, self.p.energy + 50)
                self.score += 500
            self.burst(CREW_X[idx], GROUND_Y - 40, (120, 220, 255), 24, 240)
            self.audio.play_rescue()
            if idx == 0:
                self.repair = Repair(self.save_mgr.get_settings()['difficulty'])
                self.audio.play_event('linh_power_start')
                self.ebullets.clear()
                self.p.inv = max(self.p.inv, 1.2)
            self.save_current_checkpoint()
        if key == "gate" and self.story.gate_open:
            self.level.gate_open = True
            self.burst(GATE_X + 13, GROUND_Y - 80, (120, 255, 200), 40, 300)
            self.checkpoint = 3240
            self.audio.play_door()
            if self.story.ambush:
                self.reveal_until = max(self.reveal_until, self.t + 6.0)
                self.say("Đã quét phục kích! Vị trí địch phía sau đã lộ.", 2.8)
            self.save_current_checkpoint()
        if key == "power":
            self.checkpoint = 2420
            self.audio.play_sfx('power')
            self.save_current_checkpoint()
        if key == "arena":
            if res.get("warp") is not None:
                wi = res["warp"]
                target_x = max(120.0, float(CREW_X[wi] - 110))
                self.p.x, self.p.y, self.p.vx, self.p.vy = target_x, float(GROUND_Y), 0.0, 0.0
                self.cam = clamp(self.p.x - W * 0.4, 0, LEVEL_W - W)
                self.say(f"Quay lại cứu {STORY_CREW[wi]} tại khoang 0{wi + 1}!", 2.5)
            elif self.story.arena and not self.level.boss_active:
                self._activate_boss()
                self.checkpoint = 4640
                self.save_current_checkpoint()
        if key == "signal":
            # The story ends only after the rescue ship and reunion epilogue.
            self.mode = "ending"
            self.v41_screen = "ending"
            self.ending_scene = RescueEnding(self.story.crew)
            if not self.practice_mode:
                crew_saved = sum(self.story.crew)
                ending_key = "all" if crew_saved == len(STORY_CREW) else ("some" if crew_saved else "alone")
                self.save_mgr.record_completion(
                    ending=ending_key,
                    score=self.score,
                    clear_time_s=self.t,
                    crew_saved=crew_saved,
                    kills=self.kills,
                )
        return res

    def _activate_boss(self):
        if self.level.boss_active:
            return
        self.level.boss_active = True
        self.story.arena = True
        self.boss = Enemy("boss", LEVEL_W - 250)
        if self.v41_mode and not self.practice_mode:
            self.queen = QueenPatterns(self.save_mgr.get_settings()["difficulty"])
            self.boss.max = self.boss.hp = self.queen.max_hp
        self.enemies.append(self.boss)
        self.audio.play_chapter_bgm(2)
        self.say("Hoàng hậu Alien xuất hiện!", 2.5, True)

    def _pop_next_radio(self):
        if self.story_pages:
            self.radio_lines = list(self.story_pages.pop(0))
            if self.v41_mode:
                self.audio.play_sfx('thought', .6)
                page = next((key for key, lines in STORY_TEXT['pages'].items()
                             if lines == self.radio_lines), None)
                if page == 'transmitter':
                    self.audio.play_event('fake_ben_signal')
                    self.sound_caption, self.caption_time = 'Giọng sao chép · tín hiệu giả', 2.5
                elif page:
                    self.audio.play_voice('story_' + page)
            self.radio_t = 3.8 if len(self.radio_lines) > 1 else 2.7
            self.knock_pattern = []
            # Match the two-beat reply and its distorted echo at the lab.
            for cue, times in [('reply', (0., .34, 1.1, 1.44)), ('reply_clue', (0., .34)),
                               ('listen', (0.,)), ('listen_clue', (0.,)), ('skip_clue', (0.,))]:
                if self.radio_lines == STORY_TEXT['pages'][cue]:
                    self.knock_pattern = [(delay, cue != 'reply' or delay > 1) for delay in times]
                    break
        else:
            self.radio_lines = []
            self.knock_pattern = []
            self.radio_t = 0.0

    def at_power_panel(self):
        # The last few metres of the gap are within reach horizontally.
        return (self.story.power is None and self.p.y <= GROUND_Y
                and 2380 <= self.p.x < POWER_X + 90)

    def enter_extension(self, index, *, saved=None):
        """Switch rooms without carrying the arena, projectiles or pending inputs."""
        from v41_extension import Extension, NAMES
        self.release_camera()
        self.input_ctrl.reset_holds()
        self.pinch_used = True
        if index == 5:
            self.victory = True
            self.open_story_prompt('signal')
            return
        step = saved.get('extension_step', 0) if saved else 0
        self.extension = room = Extension(index, step)
        self.chapter = index
        self.story.arena = self.story.gate_open = True
        self.story.return_to = None
        self.level = Level()
        self.level.gate_open = True
        self.level.platforms.clear()
        self.zones = zones.Zones()
        self.zones._arrival = self.t
        self.victory = False
        self.queen = self.boss = self.finisher = self.repair = self.relay = None
        self.trans = self.memory = self.story_prompt = None
        self.end_t = self.timestop = self.shake = self.flash = 0.
        self.radio_t = self.caption_time = self.msg_t = 0.
        self.story_pages.clear()
        self.radio_lines.clear()
        self.sprites.clear_actors()
        for items in (self.ebullets, self.pshots, self.orbs, self.parts, self.arcs, self.dead_enemies):
            items.clear()
        self.patrols = Patrols(room.spawns, self.save_mgr.get_settings()['difficulty'])
        self.enemies = []
        defeated = set(saved['defeated_enemies']) if saved else set()
        for kind, x in room.spawns:
            key = f'{kind}@{x}'
            if key not in defeated:
                enemy = Enemy(kind, x)
                enemy.spawn_key = key
                self.enemies.append(enemy)
        if saved:
            self.patrols.restore(saved)
        p = self.p
        self.checkpoint = float(saved['checkpoint_x']) if saved else 4480.
        p.x, p.y, p.vx, p.vy = self.checkpoint, float(GROUND_Y), 0., 0.
        p.on_ground, p.face, p.inv = True, 1, 2.
        if not saved:
            p.hp = min(100., p.hp + 35.)
        self.followers[:] = [p.x] * len(self.followers)
        self.cam = self.zones.camera(self, p.x - W * .4)
        self.audio.play_chapter_bgm(index - 3)
        if not saved:
            self.say(f'Chương {index + 1} · {NAMES[index]}', 2.3)
            self.save_current_checkpoint()
        elif step == 3 and f'memory_{index}' not in self.story.seen:
            self._start_memory(index)

    @property
    def portal(self):
        return self.zones.portal(self)

    def nearby_action(self):
        x = self.p.x
        if self.repair:
            return None
        if action := self.zones.nearby(self):
            return action
        if self.at_lamp():
            return LAMP_X, 'Nháy đèn đáp lại An', 0
        for i, cx in enumerate(CREW_X):
            if not self.crew[i] and abs(cx - x) < 120:
                return cx, 'Cứu ' + STORY_CREW[i], 0
        if self.boss and self.boss.hp > 0 and abs(x - JAMMER_X) < 110 and self.jammer_cd <= 0 and self.t >= self.reveal_until:
            return JAMMER_X, 'Phá giáp Hoàng hậu', 0
        if self.at_power_panel():
            return POWER_X, 'Chọn nguồn điện', 0
        if not self.level.gate_open and abs(x - GATE_X) < 140:
            return GATE_X, 'Mở cửa', 1
        for left, right in (OXY_STATION_V41, OXY_STATION):
            if left <= x <= right and self.mask_t <= 0:
                return (left + right) / 2, 'Lấy oxy', .6
        return None

    def draw_lamp(self, cam, oy):
        x, y = round(LAMP_X - cam), round(GROUND_Y + oy)
        active = self.story.lamp_answered
        tint = (83, 255, 200) if active else (255, 211, 99)
        pos = (x, y-67)
        pygame.draw.rect(self.screen, (10, 32, 51), (x-12, y-58, 24, 58), border_radius=4)
        for i in range(3):
            pygame.draw.rect(self.screen, tint, (x-7, y-15-i*8, 14, 3))
        pygame.draw.circle(self.screen, (5, 26, 42), pos, 22)
        pygame.draw.circle(self.screen, tint, pos, 18, 2)
        pygame.draw.circle(self.screen, tint, pos, 9 if active else 6+int(3*math.sin(7*self.t)))
        if self.lamp_flash:
            r = int((2.5-self.lamp_flash)*240) % 180
            pygame.draw.circle(self.screen, tint, pos, r, 2)
            for i in range(1, 7):
                pygame.draw.line(self.screen, tint, (x+70*i-30, y-4), (x+70*i, y-4), 4)

    def draw_assists(self, cam, oy):
        target = self.aim_target()
        if target and not self.trans:
            cx, cy = target.rect().center
            cx, cy = round(cx - cam), round(cy + oy)
            r = 11 + round(2 * math.sin(self.t * 6))
            for dx in (-1, 1):
                for dy in (-1, 1):
                    x, y = cx + dx*r, cy + dy*r
                    pts = [(x - dx*7, y), (x, y), (x, y - dy*7)]
                    pygame.draw.lines(self.screen, (5, 24, 36), False, pts, 4)
                    pygame.draw.lines(self.screen, (255, 221, 107), False, pts, 2)
        action = None if self.practice_mode else self.nearby_action()
        if action:
            world_x, label, hold = action
            key = 'E'
            if self.inp.name == 'WEBCAM':
                key = HAND_POSES[self.hand_profile._live['interact']] + (f' {hold:g}s' if hold else '')
            text = self.f_s.render(f'[{key}]  {label}', True, (237, 255, 248))
            box = text.get_rect().inflate(30, 16)
            box.centerx = round(clamp(world_x - cam, box.w/2 + 8, W - box.w/2 - 8))
            box.bottom = round(GROUND_Y - max(139, self.p.size[1] + 12) + oy)
            color = (93, 247, 193)
            pygame.draw.rect(self.screen, (5, 24, 36), box, border_radius=9)
            pygame.draw.rect(self.screen, color, box, 2, border_radius=9)
            self.screen.blit(text, text.get_rect(center=box.center))
            x, y = box.midbottom
            pygame.draw.polygon(self.screen, color, [(x-7,y), (x+7,y), (x,y+9)])
            if hold and (self.inp.name == 'WEBCAM' or hold == zones.HOLD):
                ratio = (self.zones.progress if hold == zones.HOLD else
                         min(1, (self.gate_hold if hold == 1 else self.gas_hold) / hold))
                pygame.draw.rect(self.screen, color, (box.x+6, box.bottom-5, (box.w-12)*ratio, 3))

    def _mission_with_direction(self):
        if hint := self.zones.mission(self):
            return hint
        if self.victory:
            return 'Hoàng hậu đã gục · Đường truyền an toàn'
        if self.relay:
            return self.relay.mission()
        if self.repair:
            guard = 'Xòe tay trái' if self.inp.name == 'WEBCAM' else 'Giữ X'
            return 'Đang che chắn cho Linh' if self.repair.covered else f'Bảo vệ Linh · {guard} gần cô ấy hoặc bắn'
        if self.boss and self.boss.phase == 2 and self.t < self.reveal_until:
            return f'Giáp hở {self.reveal_until - self.t:.1f}s · Tấn công ngay!'
        if self.at_lamp():
            return 'Đáp đèn · Mở giáp trùm 4 giây'
        base = self.story.mission(self.p.x)
        tx = None
        use = 'Chụm tay phải' if self.inp.name == 'WEBCAM' else '[E]'
        for i, cx in enumerate(CREW_X):
            if not self.crew[i] and abs(cx - self.p.x) < 120:
                return f'{use}  Mở khoang 0{i+1} · {STORY_CREW[i]}'
        if OXY_STATION_V41[0] <= self.p.x <= OXY_STATION_V41[1] and not self.mask_t:
            return f'{use}  Lấy oxy trước khi nhảy'
        if self.level.boss_active and abs(self.p.x - JAMMER_X) < 90 and self.jammer_cd <= 0:
            return f'{use}  Gây nhiễu, mở giáp'
        if self.story.return_to is not None:
            tx = CREW_X[self.story.return_to]
        elif self.level.boss_active:
            tx = JAMMER_X if self.jammer_cd <= 0 else None
        elif 'linh' not in self.story.seen and self.p.x < 1170:
            tx = CREW_X[0]
        elif self.story.power is None and self.p.x < 2430:
            tx = POWER_X
        elif 'minh' not in self.story.seen and self.p.x < 2870:
            tx = CREW_X[1]
        elif not self.level.gate_open and self.p.x < GATE_X:
            tx = GATE_X
        elif 'an' not in self.story.seen and self.p.x < 4370:
            tx = CREW_X[2]
        elif not self.level.boss_active:
            tx = BOSS_X
        if tx is None:
            return base
        dx = tx - self.p.x
        if tx == BOSS_X:
            return f"{base} → {max(0, int(dx // 10))}m"
        if abs(dx) < 80:
            return f"{base} {use}"
        arrow = "→" if dx > 0 else "←"
        return f"{base} {arrow} {int(abs(dx) // 10)}m"

    def at_lamp(self):
        return (self.v41_mode and not self.practice_mode and not self.story.lamp_answered
                and not self.story.arena and abs(self.p.x - LAMP_X) <= 125)

    def save_current_checkpoint(self):
        if self.practice_mode or not self.v41_mode or self.p.hp <= 0 or self.victory:
            return False
        x = float(self.checkpoint or CHECKPOINTS[0])
        ch_at_x = max(i for i, chapter_x in enumerate(CHAPTER_X) if x >= chapter_x)
        ch = max(0, int(self.chapter), ch_at_x)
        if self.extension:
            x = self.checkpoint = clamp(self.p.x, 4440., 5460.)
        live = {getattr(e, 'spawn_key', None) for e in self.enemies
                if e.hp > 0 and not getattr(e, 'respawned', False)}
        saved = self.save_mgr.save_checkpoint(
            defend_linh=bool(self.repair), elapsed_s=self.t,
            defeated_enemies=[f'{k}@{x}' for k, x in self.patrols.spawns if f'{k}@{x}' not in live],
            respawn_timers=self.patrols.snapshot(),
            story=self.story,
            chapter=ch,
            extension_step=self.extension.step if self.extension else 0,
            checkpoint_x=x,
            player=dict(hp=self.p.hp, energy=self.p.energy, form=self.p.form,
                        form_t=self.p.form_t, charge=self.p.charge, mask_t=self.mask_t),
            kills=self.kills,
            score=self.score,
            boss_phase=(self.boss.phase if self.boss and not self.victory else 0),
            boss_hp=(self.boss.hp if self.boss and not self.victory else 0),
        )

        if saved:
            self.checkpoint = self.save_mgr.data['campaign']['checkpoint_x']
        self.checkpoint_timer = 2.7
        label = 'Mốc chơi lại tạm thời' if self.save_mgr.replaying else 'Đã lưu mốc'
        self.checkpoint_note = (label + '  ·  ' + station_name(self.save_mgr.data['campaign'])
                                if saved else 'Không ghi được điểm lưu')
        self.audio.play_sfx('checkpoint' if saved else 'warning')
        return saved

    def load_saved_checkpoint(self):
        cp = self.save_mgr.load_checkpoint()
        if not cp:
            return False
        self.practice_mode = False
        self.save_mgr.practice_mode = False
        self.story = Story.from_dict(cp["story"])
        ch = max(0, min(4, int(cp.get("chapter", 0))))
        self.reset(chapter_start=ch, keep_story=True)
        self.p.x = float(cp.get("checkpoint_x", CHECKPOINTS[min(2, ch)]))
        self.chapter = ch
        # Older saves at chapter start already contain choices made further on.
        if ch == 0 and self.p.x == 120 and 'linh' in self.story.seen:
            self.p.x = 990.
        elif ch == 1 and self.p.x == 2420:
            if self.story.gate_open:
                self.p.x = 3240.
            elif 'minh' in self.story.seen:
                self.p.x = 2690.
        self.checkpoint = self.p.x
        self.t = cp.get('elapsed_s', 0.)
        self.cam = clamp(self.p.x - W * .4, 0, LEVEL_W - W)
        self.enemies = [e for e in self.enemies if e.spawn_key not in cp['defeated_enemies']]
        self.patrols.restore(cp)
        self.p.inv = 2.
        self.p.y = float(GROUND_Y)
        pl = cp.get("player", {})
        floor = 65. if cp.get('boss_phase') == 2 else 40.
        self.p.hp = max(floor, float(pl.get("hp", 100.0)))
        self.p.energy = float(pl.get("energy", 0.0))
        self.p.form = pl.get("form", "human") if pl.get("form") in FORMS else "human"
        self.p.form_t = min(pl.get('form_t') or FORMS[self.p.form]['dur'], FORMS[self.p.form]['dur'])
        self.p.charge = pl.get('charge', 0)
        self.mask_t = pl.get('mask_t', 0)
        self.kills = int(cp.get("kills", 0))
        self.score = int(cp.get("score", 0))
        self.level.gate_open = bool(self.story.gate_open)
        self.mode = "play"
        self.v41_screen = "hud"
        if ch < 3:
            self.audio.play_chapter_bgm(ch)
        if ch in ROOM_NAMES:
            self.enter_extension(ch, saved=cp)
        elif self.story.arena:
            self._activate_boss()
            boss_phase = int(cp.get('boss_phase', 0))
            if self.boss and boss_phase > 0:
                self.boss.phase = boss_phase
                boss_hp = float(cp.get('boss_hp', 0.0))
                if boss_hp > 0:
                    self.boss.hp = min(self.boss.max, boss_hp)
        elif cp.get('defend_linh') and self.crew[0]:
            self.repair = Repair(self.save_mgr.get_settings()['difficulty'])
            self.story_pages = [STORY_TEXT['pages']['linh']]
            self._pop_next_radio()
        elif not self.story.arena:
            for i in range(2):
                if f'relay_{i}_0' in self.story.seen and f'relay_{i}_3' not in self.story.seen:
                    from v41_relay import Relay
                    step = sum(f'relay_{i}_{n}' in self.story.seen for n in (1, 2))
                    self.relay = Relay(i, step)
                    break
        if GAS[0] < self.p.x < GAS[1]:
            self.mask_t = max(self.mask_t, 5.)
        self.checkpoint_timer = 2.5
        self.checkpoint_note = 'Tiếp tục  ·  ' + station_name(dict(cp, checkpoint_x=self.p.x))
        self.audio.play_sfx('restore')
        return True

    def build_v41_ui_state(self, s):
        p = self.p
        knock = self.audio.knock_cue.state
        saved = self.save_mgr.hud_progress()
        has_save = saved['campaign']['has_checkpoint']
        sett = self.save_mgr.get_settings()
        prompt_data = None
        speaker = "TÍN HIỆU KHOANG TÀU"
        prompt_lines = []
        prompt_choices = []
        if self.story_prompt:
            sc = self.story_prompt["scene"]
            speaker = sc["title"]
            prompt_lines = list(sc["lines"])
            prompt_choices = [
                {"id": f"choice_{i}", "label": lbl}
                for i, lbl in enumerate(sc["choices"])
            ]
            prompt_data = dict(
                title=sc["title"],
                lines=sc["lines"],
                choices=sc["choices"],
                selected=self.story_prompt["selected"],
                can_skip=self.story_prompt["key"] in ("intro", "power", "signal"),
            )
        cam_surf = None
        if sett["camera_preview"] and s.get("preview") is not None:
            try:
                cam_surf = pygame.surfarray.make_surface(s["preview"].swapaxes(0, 1))
            except Exception:
                cam_surf = None
        yolo_active = bool(getattr(self.inp, 'yolo', None))
        object_labels = {'cell phone': 'điện thoại', 'phone': 'điện thoại',
                         'bottle': 'chai nước', 'cup': 'cốc', 'book': 'sách', 'remote': 'điều khiển'}
        current_objects = [object_labels.get(name, name) for name in sorted(s.get('objects', ()))]
        yolo_warning = s.get('yolo_warning') or getattr(self.inp, 'yolo_warning', '')
        yolo_status = ('YOLO lỗi' if yolo_warning else
                       ('YOLO • ' + ', '.join(current_objects[:2]) if current_objects else
                        'YOLO • đang quét' if yolo_active else 'YOLO • tắt'))
        crew_saved = sum(self.crew)
        ending_lines = self.story.ending() if self.mode == "win" else Story.failure(self.last_damage_cause)
        if self.mode == 'lose' and self.boss and self.boss.phase == 2:
            ending_lines = [*ending_lines, 'Phá giáp bằng bảng nhiễu hoặc radar của Ben, rồi đổi dạng đánh mạnh.']
        ending_title = (
            "CHIẾN THẮNG — KẾT THÚC TRỌN VẸN (3/3)" if crew_saved == 3
            else (f"CHIẾN THẮNG — CỨU ĐƯỢC {crew_saved}/3 ĐỒNG ĐỘI" if crew_saved > 0
                  else "CHIẾN THẮNG — MỘT MÌNH RỜI TRẠM (0/3)")
        )
        in_gas_area = GAS[0] - 120 <= p.x <= GAS[1] + 80
        oxygen_pct = int(min(100, self.mask_t / (12.0 if self.story.fan else 8.0) * 100)) if (in_gas_area or self.mask_t > 0) else None
        master_vol = float(sett.get("master_vol", 0.85))
        repair = self.repair
        sides = {'left' if e.x < Repair.x else 'right' for e in self.enemies
                 if e.hp > 0 and getattr(e, 'raider', False)}
        heads = {'Ben': (round(p.x - self.cam), round(p.y - p.size[1]))}
        for i, cx in enumerate(self.followers):
            anchor = ((Repair.x, GROUND_Y - 58) if repair and cx == Repair.x
                      else (p.x - p.face * (50 + i * 34), p.y - 52))
            if cx in CREW_X:
                heads[STORY_CREW[CREW_X.index(cx)]] = (round(anchor[0] - self.cam), round(anchor[1]))
        target = self.aim_target() if self.mode == 'play' else None
        return dict(
            relay_x=round(self.relay.target_x - self.cam) if self.relay else None,
            speaker_heads=heads, radio_t=self.radio_t, thought_collapsed=self.thought_collapsed,
            target_rect=target.rect().move(-round(self.cam), 0) if target else None,
            guard_left=repair.duration - repair.elapsed if repair else 0,
            guard_duration=Repair.duration, guard_hp=repair.hp if repair else 0,
            guard_max_hp=repair.max_hp if repair else 0, guard_covered=bool(repair and repair.covered),
            guard_direction='both' if len(sides) == 2 else next(iter(sides), ''),
            gesture_context=s.get('gesture_context', 'COMBAT'), gesture_hint=s.get('gesture_hint', ''),
            gesture_detected=s.get('physical_gesture') or s.get('detected_gesture', ''),
            hand_rows=self.hand_profile.rows() if self.hand_editor else None,
            hand_feedback=self.hand_feedback, solo=bool(s.get('solo')),
            shared_pose=self.hand_profile.draft['melee'] == self.hand_profile.draft['interact'],
            hand_labels={k: HAND_POSES[v] for k, v in self.hand_profile._live.items() if v in HAND_POSES},
            hand_warning=s.get('warning', ''),
            gesture_action=s.get('gesture_action') or '',
            sound_caption=self.sound_caption if self.caption_time > 0 and sett['sound_captions'] else '',
            hp=p.hp, max_hp=100, energy=p.energy, max_energy=100,
            form=p.form, form_vn=FORMS[p.form]["vn"], form_t=p.form_t, form_timer=p.form_t,
            abilities=ABIL[p.form], cd=dict(p.cd), cooldowns=dict(p.cd),
            score=self.score, kills=self.kills, elapsed_s=self.t,
            crew=list(self.crew), crew_rescued=list(self.crew),
            crew_saved=crew_saved, rescued_count=crew_saved,
            chapter=self.chapter if self.extension else zones.area(p.x),
            chapter_name=(f'CHƯƠNG {self.chapter+1} · {ROOM_NAMES[self.chapter]}' if self.extension
                          else CHAPTER_NAMES[zones.area(p.x)]),
            checkpoint_name=station_name(saved['campaign']), checkpoint_note=self.checkpoint_note if self.checkpoint_timer > 0 else '',
            head=(round(p.x - self.cam), round(p.y - p.size[1])),
            hints=self.story_prompt['scene'].get('hints', []) if self.story_prompt else [],
            defending=bool(self.repair), near_action=bool(self.nearby_action()),
            mission=self.story.mission(p.x),
            mission_hint=self._mission_with_direction(),
            radio_lines=list(self.radio_lines),
            radio_speaker=self.radio_speaker, radio_echo=self.knock_flash > 0,
            boss_armor_open=bool(not self.victory and self.boss and self.boss.phase == 2 and self.t < self.reveal_until),
            armor_hint=bool(not self.victory and self.crew[2] and self.boss and self.boss.phase == 2 and self.t < self.reveal_until),
            oxygen=oxygen_pct,
            boss_hp=self.boss.hp if self.boss and self.boss.hp > 0 else 0,
            boss_max=self.boss.max if self.boss else 80,
            boss_max_hp=self.boss.max if self.boss else 80,
            boss_phase=self.boss.phase if self.boss else 1,
            boss_armored=bool(self.boss and self.boss.phase == 2 and self.t >= self.reveal_until),
            fan=self.story.fan, scan=self.story.scan,
            mask_t=self.mask_t, warning=s.get("warning", ""),
            camera_lost=bool(s.get("warning")),
            preview=s.get("preview") if sett['camera_preview'] else None, webcam_surface=cam_surf,
            yolo_active=yolo_active, yolo_warning=yolo_warning,
            yolo_status=yolo_status, yolo_objects=set(s.get('objects', ())),
            control_status=self.control_status, intro_elapsed=self.intro_elapsed,
            shot_range=SHOT_RANGE[p.form],
            inp_name=self.inp.name, is_webcam=self.inp.name == 'WEBCAM',
            hands_practice=self.hands_practice, wheel_pick_form=self.sel_form,
            has_save=has_save, has_checkpoint=has_save, input_mode=self.inp.name,
            best_score=saved['best_records']['best_score'],
            best_rescued=saved['best_records']['best_crew_saved'],
            unlocked_chapters=max(1, len(saved.get("unlocked_chapters", [0]))),
            settings=dict(sett, camera_id=self.camera_id),
            sound_enabled=sett['sound_enabled'] and master_vol > 0,
            voice=sett['voice_vol'], ui=sett['ui_vol'],
            master=master_vol,
            bgm=float(sett.get("bgm_vol", 0.65)),
            sfx=float(sett.get("sfx_vol", 0.85)),
            knock=knock, knock_state=knock, journal_page=self.journal_page,
            intro_lines=['Trạm Orion-9 mất liên lạc. Ben đến trước tàu cứu hộ.', *prompt_lines],
            story_prompt=prompt_data,
            speaker=speaker, lines=prompt_lines, choices=prompt_choices,
            journal=list(self.story.journal) or ["Chưa ghi nhận manh mối nào."],
            show_journal=self.show_journal,
            win=self.mode == "win", victory=self.mode == "win",
            ending_title=ending_title,
            summary=" ".join(ending_lines),
            cause_hint=" ".join(ending_lines),
            ending_lines=ending_lines,
            profile_form=self.profile_form, selected_form=self.profile_form,
            practice_mode=self.practice_mode,
            practice_tried=self.practice_tried, practice_tools=self.practice_tools,
            practice_target=self.trans['form'] if self.trans else None,
            speed_label=f'{self.practice_speed:g}×',
            practice_hp=self.enemies[0].hp if self.enemies else 0,
            practice_max=self.enemies[0].max if self.enemies else 0,
            active_skill='guard' if p.guard else ({'attack':'melee','skill':'special'}.get(self.anim_action, self.anim_action) if self.anim_action_t else None),
            practice_enemy=self.practice_enemy_kind, enemy=self.practice_enemy_kind,
            msg=self.msg if self.msg_t > 0 else "",
            jammer_ready=(self.boss is not None and self.jammer_cd <= 0),
            selecting=self.select_t > 0,
            sel_form=self.sel_form,
        )

    def cancel_camera_request(self):
        with self.camera_lock:
            self.camera_request = None
            unused, self.camera_result = self.camera_result, None
        if unused and unused[0]:
            unused[0].close()

    def switch_controls(self, mode):
        self.cancel_camera_request()
        self.hands_practice = False
        self.hand_latches.clear()
        self.input_ctrl.reset_holds()
        self.release_camera()
        self.inp.close()
        self.inp = MouseInput(keyboard_only=mode == 'keyboard')
        self.control_status = 'Đang dùng ' + self.inp.name.lower()
        if mode != 'webcam':
            return
        device = self.camera_id
        self.control_status = f'Đang mở camera {device}… Tạm dùng chuột và bàn phím.'
        request = self.camera_request = object()

        def connect():
            try:
                camera, error = CameraInput(device, self.camera_yolo), None
            except Exception as exc:
                camera, error = None, str(exc)
            with self.camera_lock:
                if self.camera_request is request:
                    self.camera_result = (camera, error)
                    return
            if camera:
                camera.close()

        threading.Thread(target=connect, name='camera-start', daemon=True).start()

    def poll_controls(self, events):
        with self.camera_lock:
            result, self.camera_result = self.camera_result, None
        if result:
            camera, error = result
            if camera:
                self.release_camera()
                self.inp.close()
                self.inp = camera
                self.control_status = f'Camera {self.camera_id} đang nhận cử chỉ một hoặc hai tay.'
                if getattr(camera, 'yolo_warning', ''):
                    self.control_status += ' Chưa bật được nhận diện đồ vật.'
            else:
                print('[!] Camera:', error)
                self.control_status = f'Không mở được camera {self.camera_id}. Đang dùng chuột và bàn phím. Chọn lại để thử.'
                self.say(self.control_status, 5, True)
        if getattr(self.inp, 'failed_reason', ''):
            self.switch_controls('mouse')
            self.control_status = 'Mất camera. Đã chuyển sang chuột và bàn phím.'
            self.say(self.control_status, 5, True)
        # Use the input instance identity instead of the global CameraInput
        # symbol here.  Tests and reconnect code may temporarily replace that
        # symbol with a factory/mock, which is not a valid second argument for
        # isinstance().  The webcam adapter exposes the stable WEBCAM name,
        # while mouse/keyboard adapters keep their own labels.
        camera_active = str(getattr(self.inp, 'name', '')).upper() == 'WEBCAM'
        if camera_active:
            if (self.memory or self.story_prompt or self.mode != 'play' or self.paused
                    or self.show_journal or self.hands_practice or self.v41_screen == 'settings'):
                gesture_context, gesture_group = 'MENU', 'pose'
            elif self.repair:
                gesture_context, gesture_group = 'INTERACTION', 'action'
            elif not self.practice_mode and self.nearby_action():
                gesture_context, gesture_group = 'INTERACTION', 'object'
            else:
                gesture_context, gesture_group = 'COMBAT', 'action'
            mode = self.hand_profile.active_mode
            if hasattr(self.inp, 'hand_mode'):
                self.inp.hand_mode = 'auto' if gesture_context == 'MENU' and mode == 'two' else mode
            if callable(getattr(self.inp, 'set_gesture_mode', None)):
                self.inp.set_gesture_mode(gesture_context, gesture_group)

        s = self.inp.poll(events)
        if not self.v41_mode or not camera_active or 'left_gesture' not in s:
            return self._merge_keyboard_backup(s, events) if camera_active else s

        targets = ['defend_linh'] if self.repair else []
        if self.zones.nearby(self):
            targets.append('portal')
        px = self.p.x
        if any(not self.crew[i] and abs(px - cx) < 120 for i, cx in enumerate(CREW_X)):
            targets.append('rescue_pod')
        if self.at_power_panel():
            targets.append('power_panel')
        if abs(px - GATE_X) < 140 and not self.level.gate_open:
            targets.append('gate')
        if any(a <= px <= b for a, b in (OXY_STATION_V41, OXY_STATION)) and self.mask_t <= 0:
            targets.append('oxygen_station')
        if self.boss and self.boss.hp > 0 and abs(px - JAMMER_X) < 110 and self.jammer_cd <= 0:
            targets.append('jammer_panel')
        if self.at_lamp():
            targets.append('lamp')
        # Never replay an event captured before a menu/context transition.
        previous_context = s.setdefault('gesture_context', gesture_context)
        if previous_context != gesture_context and 'MENU' not in (gesture_context, previous_context):
            # Preserve movement and firing while the camera changes detection group.
            s.update(gesture_context=gesture_context, object_gesture=None, action_gesture=None)
            if s.get('right_gesture') != 'gun':
                s.update(right_gesture='none', rg='NONE')
        if s['gesture_context'] != gesture_context or s.get('warning'):
            s.update(left_gesture='none', right_gesture='none', action_gesture=None,
                     object_gesture=None, lg='NONE', rg='NONE', stick={}, r_swipe=False,
                     both_fists=False, gesture_context=gesture_context)
        s['defending'] = bool(self.repair)
        s = self.hand_profile.adapt(s, self.input_ctrl.wheel_open)
        # A detector may briefly output 'none' after a scene change. Wait for
        # a different stable pose before reusing a menu command on the next screen.
        for side, held in tuple(self.hand_latches.items()):
            pose = s.get(side + '_gesture')
            if pose and pose != 'none' and pose != held:
                del self.hand_latches[side]
            elif pose == held:
                s[side + '_gesture'] = 'none'
                s['lg' if side == 'left' else 'rg'] = 'NONE'
        # The older classifier can call a half-formed OK a pinch before the
        # stable pose is known. In menus only accept the kit's confirmed pose.
        if gesture_context == 'MENU':
            s.update(lg='NONE', rg='NONE')
        frame = self.input_ctrl.update_webcam(
            s, now=time.monotonic(), omnitrix_ready=self.practice_mode or (self.p.form == 'human' and self.p.energy >= 100),
            is_bigchill=self.p.form == 'bigchill', story_prompt=bool(self.story_prompt),
            nearby_targets=targets,
        )
        if frame.journal_pressed:
            self.hand_latches['left'] = 'hi'
        if frame.pause_pressed or frame.wheel_cancelled or frame.gesture_action == 'cancel':
            for side in ('left', 'right'):
                if s.get(side + '_gesture') == 'down_thumb':
                    self.hand_latches[side] = 'down_thumb'
        if frame.choice_confirm or frame.selected_form or (frame.interact_pressed and s.get('right_gesture') == 'ok'):
            for side in ('left', 'right'):
                if s.get(side + '_gesture') in ('pinch', 'ok'):
                    self.hand_latches[side] = s[side + '_gesture']
        s['gesture_context'] = frame.gesture_context or s.get('gesture_context', 'COMBAT')
        s['gesture_action'] = frame.gesture_action or s.get('action_gesture') or s.get('object_gesture')
        s['gesture_id'] = frame.gesture_id or s.get('right_gesture') or s.get('left_gesture')
        s['gesture_group'] = s.get('gesture_group', 'pose')
        s['detected_gesture'] = s['gesture_id'] if s['gesture_id'] not in (None, 'none') else 'Chờ nhận tay'
        s['gesture_hint'] = self.hand_profile.hint(gesture_context, s.get('solo'), frame.wheel_open)
        if self.repair and not s.get('solo') and gesture_context == 'INTERACTION':
            s['gesture_hint'] = 'Xòe trái trong vòng để chắn · Bắn bằng tay phải'
        action = frame.gesture_action
        new_action = action if self.last_gesture != action else None
        self.last_gesture = action
        if action:
            self.gesture_notice, self.notice_time = action, 1.3
        if frame.status_msg:
            s['warning'] = frame.status_msg
        if frame.stale:
            s.update(move=0, fly=0, jump=False, aim_vec=None, rg='NONE', lg='NONE',
                     fingers=-1, both_fists=False, r_swipe=False)
            return self._merge_keyboard_backup(s, events)

        if self.memory:
            if frame.choice_confirm and self.memory.elapsed > .45:
                self._finish_memory()
            s.update(move=0, jump=False, rg='NONE', lg='NONE', r_swipe=False)
            return s

        # Bridge the tested InputFrame contract into the original gameplay
        # controls so keyboard/mouse and older scripted tests remain intact.
        s['move'] = frame.move_x if abs(frame.move_x) > .04 else 0
        s['fly'] = -1 if frame.move_y < -0.25 else 1 if frame.move_y > 0.25 else 0
        s['jump'] = bool(frame.jump_pressed or frame.jump_held)
        s['aim_vec'] = frame.aim_vec or s.get('aim_vec')
        s.update(rg='NONE', lg='NONE', both_fists=False, r_swipe=False, managed_wheel=True)
        s['cover_linh'] = bool(self.repair and frame.guard_held)
        if frame.shoot_held:
            s['rg'] = 'GUN'
        elif frame.melee_held:
            s['rg'] = 'FIST'
        elif frame.guard_held:
            s['rg'] = 'OPEN'
        elif frame.special_held:
            s['rg'] = 'V'
        elif frame.interact_held and frame.gesture_context == 'INTERACTION':
            s['rg'] = 'PINCH'
        s['r_swipe'] = bool(frame.dash_pressed or frame.dash_held or s.get('r_swipe'))
        if new_action == 'toggle_thought':
            self.thought_collapsed = not self.thought_collapsed
        elif new_action == 'toggle_hints':
            self.change_setting('setting_gesture_hints')
        self.select_t = self.input_ctrl.wheel_timeout_t if frame.wheel_open else 0.
        self.sel_form = frame.wheel_focus_form or self.input_ctrl.wheel_pick_form
        if frame.wheel_open or frame.wheel_arm_progress > 0:
            s.update(move=0, jump=False, rg='NONE', r_swipe=False)
        if frame.selected_form and frame.selected_form in FORMS and not self.trans:
            if self.practice_mode:
                self.practice_switch(frame.selected_form)
            elif frame.selected_form != 'human' and self.p.form == 'human':
                self.start_transform(frame.selected_form)
            elif frame.selected_form == 'human' and self.p.form != 'human':
                self.start_revert()

        if frame.wheel_open or frame.wheel_cancelled or frame.selected_form:
            return s
        cancel = frame.pause_pressed or new_action == 'cancel'
        if self.show_journal:
            if cancel or frame.choice_confirm or frame.journal_pressed:
                self._apply_ui_action({'id': 'journal_close'})
            elif frame.choice_dir:
                self.page_journal(-frame.choice_dir)
            return s
        if frame.journal_pressed and not self.paused and self.v41_screen != 'settings':
            if self.practice_mode:
                self.hands_practice = not self.hands_practice
                return s
            if self.mode == 'play' or self.story_prompt:
                self._apply_ui_action({'id': 'open_journal'})
                return s
        if self.story_prompt:
            if cancel:
                if self.story_prompt['key'] == 'intro':
                    self.audio.stop_intro()
                    self.story_prompt = None
                    self.mode, self.v41_screen = 'menu', 'lobby'
                elif self.story_prompt['key'] in ('power', 'signal'):
                    self.commit_story_choice(0, skip=True)
                return s
            choices = self.story_prompt['scene']['choices']
            if frame.choice_dir and choices:
                self.story_prompt['selected'] = (self.story_prompt['selected'] + frame.choice_dir) % len(choices)
            if frame.choice_confirm and choices:
                selected = self.story_prompt['selected']
                self.commit_story_choice(selected, skip=selected == 2)
        elif gesture_context == 'MENU':
            if cancel:
                if self.hands_practice:
                    self.hands_practice = False
                elif self.v41_screen != 'lobby':
                    self._apply_ui_action({'id':'back'})
                return s
            if self.mode == 'menu' and self.v41_screen == 'lobby' and new_action in ('show_help', 'open_settings'):
                self.settings_return = 'lobby'
                self.v41_screen = 'guide' if new_action == 'show_help' else 'settings'
                return s
            if frame.choice_dir:
                self.audio.play_ui_click()
            act = self.ui.handle_gesture_nav(frame.choice_dir, frame.choice_confirm)
            if act:
                self._apply_ui_action(act)
                if self.paused or self.mode != 'play' or not self.practice_mode:
                    self.hands_practice = False
            return s
        if frame.pause_pressed and self.mode == 'play' and not self.story_prompt:
            self.audio.play_event('ui_pause')
            self.paused = True
        return self._merge_keyboard_backup(s, events)

    def _merge_keyboard_backup(self, s, events):
        """Allow keyboard/mouse movement and skills to work seamlessly during webcam lag or hand loss."""
        if not pygame.display.get_init() or self.mode != 'play':
            return s
        if self.memory or self.story_prompt or self.show_journal or self.paused or self.hands_practice:
            return s
        kb_inp = getattr(self, '_kb_backup', None)
        if kb_inp is None:
            kb_inp = self._kb_backup = MouseInput()
        kb = kb_inp.poll(events)
        kb_active = bool(
            kb['move'] or kb['jump'] or kb['fly'] or kb['rg'] != 'NONE'
            or kb['r_swipe'] or kb['fingers'] != -1 or kb['objects']
        )
        s['kb_active'] = kb_active
        if not kb_active:
            return s
        if kb['move']:
            s['move'] = kb['move']
        if kb['jump']:
            s['jump'] = True
        if kb['fly']:
            s['fly'] = kb['fly']
        if kb['rg'] != 'NONE':
            s['rg'] = kb['rg']
            s['has_R'] = True
        if kb['r_swipe']:
            s['r_swipe'] = True
        if kb['fingers'] != -1:
            s['kb_fingers'] = kb['fingers']
            s['fingers'] = kb['fingers']
        if kb['aim_mouse'] and not s.get('aim_vec'):
            s['aim_mouse'] = kb['aim_mouse']
        if kb['objects']:
            s['objects'] = set(s.get('objects', ())) | kb['objects']
        return s

    def change_setting(self, action):
        cfg = self.save_mgr.get_settings()
        option = action.removeprefix('setting_')
        if option in ('webcam', 'mouse', 'keyboard'):
            change = dict(control_mode=option)
            self.switch_controls(option)
        elif option == 'camera':
            self.camera_id = (self.camera_id + 1) % 4
            change = dict(camera_id=self.camera_id)
            if self.inp.name == 'WEBCAM' or self.camera_request:
                self.switch_controls('webcam')
        elif option == 'preview':
            change = dict(camera_preview=not cfg['camera_preview'])
        elif option == 'aim':
            change = dict(auto_aim=not cfg['auto_aim'])
        elif option == 'diff':
            modes = ('easy', 'normal', 'hard')
            change = dict(difficulty=modes[(modes.index(cfg['difficulty']) + 1) % len(modes)])
        elif option in ('gesture_hints', 'sound_captions', 'reduced_flash', 'reduced_shake', 'sound_enabled'):
            change = {option: not cfg[option]}
        elif option in ('thought_mode', 'thought_size'):
            values = ('all', 'reduced', 'off') if option == 'thought_mode' else ('small', 'normal', 'large')
            change = {option: values[(values.index(cfg[option]) + 1) % len(values)]}
        elif option in ('sound', 'bgm', 'sfx', 'voice', 'ui'):
            key = ('master' if option == 'sound' else option) + '_vol'
            change = {key: min(1., round(cfg[key] + .1, 2)) if cfg[key] < 1 else 0.}
        else:
            return
        cfg = self.save_mgr.update_settings(**change)
        if 'difficulty' in change:
            self.patrols.delay, self.patrols.capacity = Patrols.limits[cfg['difficulty']]
        if self.practice_mode:
            # A deliberate preferences edit must never serialize the training session.
            SaveManager(path=self.save_mgr.path).update_settings(**change)
        self.audio.apply_settings(cfg)

    def handle_v41_event(self, event):
        if event.type in (pygame.WINDOWFOCUSLOST, pygame.WINDOWFOCUSGAINED):
            self.audio.set_focus(event.type == pygame.WINDOWFOCUSGAINED)
            if event.type == pygame.WINDOWFOCUSLOST:
                self.ui_click_held = self.hud_guard = False
                self.input_ctrl.reset_holds()
            return True
        if self.memory:
            click = event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
            if self.memory.elapsed > .45 and (click or (event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_ESCAPE))):
                self.ui_click_held = click
                self._finish_memory()
            return event.type != pygame.QUIT
        if event.type == pygame.MOUSEMOTION and self.story_prompt and not self.show_journal:
            hit = self.ui.hit_test(event.pos)
            if hit:
                ids = ['intro_reply', 'intro_listen', 'intro_skip'] if self.story_prompt['key'] == 'intro' else ['choice_0', 'choice_1']
                if hit.id in ids:
                    self.story_prompt['selected'] = ids.index(hit.id)
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.ui_click_held = self.hud_guard = False
        if event.type == pygame.KEYDOWN:
            if self.mode == 'ending' and self.ending_scene:
                if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_RIGHT):
                    if self.ending_scene.advance():
                        self.ending_scene = None
                        self.mode, self.v41_screen = 'win', 'result'
                        self.audio.play_result(True)
                return True
            if self.show_journal:
                if event.key in (pygame.K_TAB, pygame.K_n, pygame.K_ESCAPE, pygame.K_RETURN):
                    self.show_journal = False
                elif event.key in (pygame.K_LEFT, pygame.K_RIGHT):
                    self.page_journal(1 if event.key == pygame.K_LEFT else -1)
                return True
            if self.practice_mode and not self.paused and pygame.K_0 <= event.key <= pygame.K_6:
                self.practice_switch(FINGER_FORM.get(event.key - pygame.K_0, 'human'))
                return True
            if self.mode == 'play' and not self.story_prompt and not self.paused:
                if event.key == pygame.K_h:
                    self.thought_collapsed = not self.thought_collapsed
                    return True
                if event.key == pygame.K_g:
                    self.change_setting('setting_gesture_hints')
                    return True
                if event.key == pygame.K_ESCAPE and self.select_t:
                    self.select_t = 0
                    return True
                if event.key in (pygame.K_ESCAPE, pygame.K_p):
                    self.audio.play_event('ui_pause')
                    self.paused = True
                    return True
                if event.key == pygame.K_RETURN and self.radio_lines and not self.select_t:
                    self._pop_next_radio()
                    return True
                if event.key == pygame.K_RETURN and not self.select_t:
                    return False
                if event.key in (pygame.K_SPACE, pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN):
                    return False
            if event.key == pygame.K_F3:
                self.debug_collision = not self.debug_collision
                self.save_mgr.update_settings(debug_collision=self.debug_collision)
                return True
            if event.key in (pygame.K_TAB, pygame.K_n) and not self.paused and self.mode == "play" and not self.practice_mode and self.story_prompt is None:
                self.show_journal, self.journal_page = True, 0
                return True
            if self.story_prompt is not None:
                if event.key == pygame.K_BACKSPACE and self.story_prompt['key'] == 'intro':
                    self.audio.stop_intro()
                    self.story_prompt = None
                    self.mode, self.v41_screen = 'menu', 'lobby'
                    return True
                choices = self.story_prompt["scene"]["choices"]
                if self.story_prompt['key'] == 'intro' and event.key in (pygame.K_LEFT, pygame.K_RIGHT):
                    self.story_prompt['selected'] = (self.story_prompt['selected'] + (1 if event.key == pygame.K_RIGHT else -1)) % 3
                    return True
                if event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_1):
                    self.story_prompt["selected"] = 0
                    return True
                if event.key in (pygame.K_RIGHT, pygame.K_d, pygame.K_2) and len(choices) > 1:
                    self.story_prompt["selected"] = 1
                    return True
                if event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_e):
                    idx = self.story_prompt['selected']
                    self.commit_story_choice(idx, skip=idx == 2)
                    return True
                if event.key in (pygame.K_TAB, pygame.K_ESCAPE) and self.story_prompt["key"] in ("intro", "power", "signal"):
                    self.commit_story_choice(0, skip=True)
                    return True
                if event.key == pygame.K_ESCAPE:
                    return True
        if not self.v41_mode:
            return False
        screen_name = "story_prompt" if (self.story_prompt or self.show_journal) else ("pause" if self.paused and self.mode == "play" else self.v41_screen)
        if self.v41_screen == 'settings':
            screen_name = 'settings'
        act = self.ui.handle_event(event, screen_name)
        if not act:
            return False
        if event.type == pygame.MOUSEBUTTONDOWN:
            self.ui_click_held = True
        return self._apply_ui_action(act)

    def _apply_ui_action(self, act):
        # The hand router and physical inputs share the same UI commands.
        action = act.get("id") or act.get("action") or ("back" if act.get("type") == "back" else "")
        if action == 'quit_game' and self.v41_screen == 'lobby':
            self.quit_requested = True
            return True
        if action in ('back', 'wheel_cancel', 'journal_close', 'pause_lobby'):
            self.audio.play_event('ui_cancel')
        elif action == 'open_pause':
            self.audio.play_event('ui_pause')
        elif action and not self.story_prompt:
            self.audio.play_ui_click()
        if self.practice_mode and not self.paused and self.practice_action(action):
            return True
        if self.v41_screen == 'settings' and action == 'open_hand_menu':
            self.hand_profile.discard()
            self.hand_editor, self.hand_feedback = True, ''
            self.ui.focus_idx = 0
            return True
        if self.hand_editor:
            if action == 'back':
                self.hand_profile.discard()
                self.hand_editor = False
            elif action == 'hand_share':
                self.hand_profile.toggle_shared()
                self.hand_feedback = 'Duyệt để lưu thay đổi.'
            elif action == 'hand_reset':
                self.hand_profile.reset()
                self.hand_feedback = 'Đã chọn mặc định. Duyệt để lưu.'
            elif action == 'hand_save':
                if self.hand_profile.save():
                    self.hand_editor = False
                    self.control_status = 'Đã lưu bảng cử chỉ. Vào phòng tập để thử.'
                    self.input_ctrl.reset_holds()
                else:
                    self.hand_feedback = 'Không ghi được tệp. Hãy thử lại.'
            elif action.startswith('hand_bind_'):
                self.hand_profile.cycle(action.removeprefix('hand_bind_'))
                self.hand_feedback = 'Đang chỉnh. Duyệt để lưu.'
            return True
        if action == 'back' and self.v41_screen == 'settings':
            self.v41_screen = self.settings_return or 'lobby'
            self.settings_return = None
        elif action in ("journal_older", "journal_newer"):
            self.page_journal(1 if action == 'journal_older' else -1)
        elif action in ("enter_lobby", "go_lobby", "back_lobby", "pause_lobby", "result_lobby", "back"):
            if action == "back" and self.paused and self.mode == "play":
                self.paused = False
            else:
                self.paused = False
                self.practice_mode = self.save_mgr.practice_mode = False
                self.save_mgr.end_replay()
                self.show_journal = False
                self.story_prompt = None
                self.mode = "menu"
                self.v41_screen = "lobby"
                self.audio.play_bgm("lobby")
        elif action in ("campaign", "start_campaign"):
            self.save_mgr.end_replay()
            self.practice_mode = False
            self.save_mgr.practice_mode = False
            self.v41_screen = "intro"
            self.reset()
            self.open_story_prompt("intro")
        elif action == "continue_campaign":
            self.save_mgr.end_replay()
            if not self.load_saved_checkpoint():
                self.reset()
                self.mode = "play"
                self.v41_screen = "hud"
        elif action == "open_mode":
            self.v41_screen = "mode"
        elif action in ("mode_webcam", "open_calibrate"):
            self.v41_screen = "calibrate"
        elif action in ("mode_keyboard", "cal_continue", "cal_keyboard", "open_chapters", "pause_chapters"):
            self.paused = False
            self.mode = "menu"
            self.v41_screen = "chapters"
        elif action in ("guide", "open_guide"):
            self.v41_screen = "guide"
        elif action in ("settings", "open_settings", "pause_settings"):
            self.settings_return = self.v41_screen
            self.v41_screen = "settings"
        elif action in ("profile", "open_profile"):
            self.v41_screen = "profile"
        elif action in ("practice", "open_practice"):
            self.practice_mode = True
            self.practice_enemy_kind = 'walker'
            self.save_mgr.practice_mode = True
            self.reset()
            self.mode = "play"
            self.v41_screen = "practice"
        elif action in ("chapter_0", "chapter_1", "chapter_2", "chapter_3", "chapter_4", "select_chapter"):
            ch = int(action.split("_")[1]) if action.startswith("chapter_") else int(act.get("chapter", 0))
            self.practice_mode = False
            self.save_mgr.practice_mode = False
            if ch in ROOM_NAMES and ch not in self.save_mgr.data['unlocked_chapters']:
                return
            self.save_mgr.end_replay()
            prior_story = self.save_mgr.data['campaign']['story']
            self.save_mgr.begin_replay()
            self.reset(chapter_start=ch)
            self.mode = "play"
            self.v41_screen = "hud"
            if ch in ROOM_NAMES:
                self.story = Story.from_dict(prior_story)
                self.story.signal = None
                self.story.seen = [key for key in self.story.seen if key != 'signal' and
                                   key not in {f'memory_{i}' for i in range(ch, 5)}]
                self.crew = list(self.story.crew)
                self.followers = [0.] * sum(self.crew)
                self.enter_extension(ch)
            else:
                self.audio.play_chapter_bgm(ch)
        elif action in ("intro_reply", "intro_listen", "intro_skip", "intro_start"):
            if self.story_prompt is None and self.story.opening is None:
                self.open_story_prompt("intro")
            if action == "intro_reply":
                self.commit_story_choice(0)
            elif action == "intro_listen":
                self.commit_story_choice(1)
            else:
                self.commit_story_choice(0, skip=True)
        elif action in ("story_choice", "choice_0", "choice_1"):
            idx = int(action.split("_")[1]) if action.startswith("choice_") else int(act.get("index", 0))
            self.commit_story_choice(idx)
        elif action == "story_skip":
            self.commit_story_choice(0, skip=True)
        elif action in ("pause_resume", "resume"):
            self.paused = False
        elif action == 'pause_reset' and self.practice_mode:
            self.paused = False
            self.practice_action('practice_reset')
        elif action == "open_pause":
            self.paused = True
        elif action == "open_wheel":
            if self.p.form == "human" and self.p.energy >= 100:
                self.select_t = 4.0
        elif action == "wheel_cancel":
            self.select_t = 0.0
        elif action.startswith("wheel_"):
            fm = action[6:]
            self.select_t = 0.0
            if self.practice_mode:
                self.practice_switch(fm)
            elif fm in FORMS and fm != "human" and self.p.energy >= 100:
                self.start_transform(fm)
            elif fm == "human" and self.p.form != "human":
                self.start_revert()
        elif action in ("pause_journal", "open_journal"):
            self.show_journal, self.journal_page = True, 0
        elif action == "journal_close":
            self.show_journal = False
        elif action.startswith('skill_') and self.mode == 'play':
            skill = action[6:]
            if (self.paused or self.victory or self.trans or self.pending_melee or self.p.dash_t > 0
                    or self.p.cd.get(skill, 0) > 0 or getattr(self.inp, 'keyboard_only', False)):
                return True
            if skill == 'guard':
                self.hud_guard = True
            else:
                cast = dict(shoot=self.do_fire, melee=self.do_melee, special=self.do_special, dash=self.do_dash)
                if skill in cast:
                    cast[skill]()
        elif action in ("result_retry", "retry_checkpoint", "restart"):
            if self.mode == 'win':
                self.save_mgr.end_replay()
                self.mode, self.v41_screen = 'menu', 'intro'
                self.reset()
                self.open_story_prompt('intro')
            elif not self.load_saved_checkpoint():
                self.reset()
                self.mode = "play"
                self.v41_screen = "hud"
        elif action.startswith('setting_'):
            self.change_setting(action)
        elif action.startswith("form_") or action == "select_profile_form":
            fm = action[5:] if action.startswith("form_") else act.get("form", "human")
            if fm in FORMS:
                self.profile_form = fm
        return True

    def page_journal(self, delta):
        last = max(0, (len(self.story.journal) - 1) // 8)
        self.journal_page = max(0, min(last, self.journal_page + delta))

    # ---------- tiện ích ----------
    def say(self, text, secs=2.0, big=False):
        self.msg, self.msg_t, self.msg_big = text, secs, big

    def burst(self, x, y, color, n=10, speed=200, shape="dot", life=.6, size=4, up=0):
        for _ in range(n):
            a, v = random.random() * 6.28, random.uniform(.3, 1) * speed
            self.parts.append(dict(x=x, y=y, vx=math.cos(a) * v, vy=math.sin(a) * v - up, life=life * random.uniform(.6, 1.2),
                                   max=life, col=color, shape=shape, size=size * random.uniform(.6, 1.3)))

    def visible(self, e):
        if not self.zones.contains(self, e.x):
            return False
        return (e.kind != "stealth" or self.t < self.reveal_until or abs(e.x - self.p.x) < 170
                or e.flash > 0 or e.anim_state == 'attack')

    # ---------- sát thương ----------
    def damage_enemy(self, e, dmg, heavy=False, burn=False, freeze=0.0, chain=False, knock=0, hit_set=None, source_form=None):
        if self.victory or e.hp <= 0:
            return False
        base_damage = dmg
        if self.v41_mode and not self.practice_mode:
            from v41_pacing import outgoing_damage
            dmg = outgoing_damage(dmg, self.save_mgr.get_settings()['difficulty'], e.kind,
                                  getattr(e, 'raider', False))
        if e.freeze > 0:
            dmg *= 1.5
        if e.kind == "boss" and e.phase == 2 and not heavy and self.t >= self.reveal_until:
            dmg *= 0.25
            if not self.armor_warned:
                self.armor_warned = True
                self.say("Giáp Hoàng hậu! Gây nhiễu hoặc dùng đòn nặng!", 3)
        e.hp = round(e.hp - dmg, 8)
        if self.v41_mode and self.t - self.last_hit_cue >= .11:
            form = source_form if source_form in FORMS else self.p.form
            self.audio.play_event(form + '_hit', .75)
            self.last_hit_cue = self.t
        e.flash = .12
        if burn: e.burn = 3.0
        if freeze and e.kind == 'boss':
            # A stream of ice must leave enough time for a complete counterattack.
            if self.t >= getattr(e, 'thaw_until', 0):
                e.freeze = min(freeze, .7)
                e.thaw_until = self.t + e.freeze + 2.25
        elif freeze:
            e.freeze = max(e.freeze, freeze)
        if knock and e.kind != "boss": e.x += knock * self.p.face
        self.burst(e.x, e.y - e.h / 2, e.col, 5)
        self.check_dead(e)
        if chain and not self.victory:
            others = sorted((o for o in self.enemies if o is not e and o.hp > 0 and math.dist(o.rect().center, e.rect().center) < (120 if self.v41_mode else 190)
                             and self.visible(o) and not any(r.clipline(e.rect().center, o.rect().center) for r in self.level.solids())
                             and (hit_set is None or id(o) not in hit_set)),
                            key=lambda o: abs(o.x - e.x))[:2]
            for o in others:
                if hit_set is not None: hit_set.add(id(o))
                self.arcs.append([e.x, e.y - e.h / 2, o.x, o.y - o.h / 2, .15, (255, 255, 120)])
                self.damage_enemy(o, base_damage * .6)
                if self.victory: break
        return True

    def check_dead(self, e):
        if e.hp > 0 or getattr(e, "dead", False):
            return
        e.dead = True
        if self.practice_mode:
            self.burst(e.x, e.y - e.h / 2, e.col, 24, 240)
            self.dead_enemies.append(dict(uid=e.uid, kind=e.kind, x=e.x, y=e.y, h=e.h, face=e.face, t=.55))
            self.sprites.set_action(e.uid, e.kind, 'death', face=e.face, force=True)
            self.practice_respawn = .75
            return
        repeat = self.v41_mode and self.patrols.defeated(e)
        if not repeat:
            self.kills += 1
            self.score += 100 if e.kind != "boss" else 2000
        spawn_key = getattr(e, 'spawn_key', None) or getattr(e, 'relay_id', None)
        if (self.v41_mode and not self.practice_mode and e.kind != 'boss' and spawn_key):
            self.save_mgr.record_defeat(spawn_key, kills=self.kills, score=self.score,
                                        respawn_timers=self.patrols.snapshot())
        self.burst(e.x, e.y - e.h / 2, e.col, 28, 260)
        if not repeat and self.p.form == "human":
            self.p.energy = min(100, self.p.energy + e.en)
        if not repeat and e.kind != "boss" and random.random() < .25:
            self.orbs.append([e.x, e.y - e.h / 2, 0.0])
        if e.kind != "boss":
            self.dead_enemies.append(dict(uid=e.uid, kind=e.kind, x=e.x, y=e.y, h=e.h, face=e.face, t=0.55))
            self.sprites.set_action(e.uid, e.kind, "death", face=e.face, force=True)
        if e.kind == "boss":
            self.victory = True
            self.pending_melee = None
            self.ebullets.clear()
            self.pshots.clear()
            self.enemies.clear()
            self.arcs.clear()
            self.trans = None
            self.timestop = self.p.dash_t = 0.0
            self.end_t = 2.5
            self.shake = 25
            self.dead_enemies.append(dict(uid=e.uid, kind=e.kind, x=e.x, y=e.y, h=e.h, face=e.face, t=1.2))
            self.sprites.set_action(e.uid, e.kind, "death", face=e.face, force=True)
            self.finisher = (e.x, e.y - e.h / 2)
            if self.v41_mode:
                self.audio.play_event('boss_finisher')
                self.sound_caption, self.caption_time = 'Tín hiệu Hoàng hậu đã tắt', 2.
            else:
                self.audio.play_result(True)
            self.say("Hoàng hậu Alien đã bị hạ!", 3, True)

    def hurt_player(self, dmg, proj=None, cause="contact"):
        if self.victory: return False
        p = self.p
        if p.inv > 0 or (p.form == "alienx" and not self.v41_mode) or self.trans or p.dash_t > 0:
            return False
        g = p.guard
        if g in ("ghost", "godguard"):
            return False
        if g == "cosmic":
            if proj: self.burst(proj["x"], proj["y"], (255, 255, 255), 6)
            return proj is None and False
        if g == "shield":
            self.burst(p.x + p.face * 24, p.y - 40, (120, 255, 220), 6)
            return False
        if g == "absorb" and proj:
            p.charge = min(100, p.charge + 12)
            self.burst(proj["x"], proj["y"], (255, 255, 90), 8)
            return False
        if g == "armor": dmg *= 0.2
        # The supplied V4.1 rules give Ben a 1.0 multiplier. V3 kept 5% resistance.
        if not (self.v41_mode and p.form == "human"):
            dmg *= FORMS[p.form]["dmg_in"]
        if not self.practice_mode:
            difficulty = self.save_mgr.get_settings()['difficulty']
            if self.v41_mode:
                from v41_pacing import incoming_damage
                dmg = incoming_damage(dmg, difficulty)
            else:
                dmg *= {'easy': .7, 'normal': 1, 'hard': 1.35}[difficulty]
            p.hp -= dmg
        self.last_damage_cause = "bullet" if proj else cause
        # Minh emergency heal once in boss arena when HP <= 30
        if p.hp > 0:
            healed = self.story.heal(p.hp)
            if healed:
                p.hp = min(100.0, p.hp + healed)
                self.burst(p.x, p.y - 40, (120, 255, 200), 18, 180)
                self.audio.play_rescue()
                self.say(f"Minh kích hoạt hồi phục khẩn cấp (+{healed} HP)!", 2.5)
        self.audio.play_sfx('hit', .65)
        p.inv = 1.05 if self.v41_mode and self.level.boss_active else .85
        p.vy = min(p.vy, -200)
        self.shake = max(self.shake, 6)
        self.burst(p.x, p.y - 40, (255, 80, 60), 8)
        self.sprites.set_action("player", p.form, "hit", face=p.face, force=True)
        return True

    # ---------- chiêu thức ----------
    def aim_target(self, reach=None):
        if not self.v41_mode or not self.save_mgr.get_settings()['auto_aim']:
            return None
        p = self.p
        x, y = p.x, p.y - p.size[1] * .62
        limit = reach or SHOT_RANGE[p.form]
        solids = self.level.solids()
        def eligible(e):
            tx, ty = e.rect().center
            return (e.hp > 0 and self.visible(e) and self.cam <= tx < self.cam + W and 0 <= ty < H
                    and math.hypot(tx - x, ty - y) <= limit
                    and not any(r.clipline(x, y, tx, ty) for r in solids))
        return min((e for e in self.enemies if eligible(e)), default=None,
                   key=lambda e: (not getattr(e, 'raider', False),
                                  abs(e.x - Repair.x) if getattr(e, 'raider', False) else math.dist((x, y), e.rect().center)))

    def shot_vector(self, target, speed, gravity=0):
        p = self.p
        if target is None:
            length = math.hypot(*p.aim)
            return (p.aim[0] / length, p.aim[1] / length) if length else (p.face, 0)
        tx, ty = target.rect().center
        dx, dy = tx - p.x, ty - (p.y - p.size[1] * .62)
        # Iterate flight time for arcing shots. Screen Y increases downwards.
        travel = 0.0
        for _ in range(5):
            lift = dy - .5 * gravity * travel ** 2
            distance = math.hypot(dx, lift)
            travel = max(0, distance - 20) / speed
        if abs(dx) > 1:
            p.face = 1 if dx > 0 else -1
        return (dx / distance, lift / distance) if distance else (p.face, 0)

    def do_fire(self):
        self.begin_action("shoot", .24)
        p = self.p
        sp = PRIMARY[p.form]
        target = self.aim_target()
        d = self.shot_vector(target, sp['speed'], sp.get('grav', 0))
        self.sprites.set_action("player", p.form, "shoot", face=p.face, force=True, duration=.24)
        muzzle = self.sprites.spawn_skill_fx(p.form, "shoot", p.x, p.y, p.size[1], p.face)
        if muzzle:
            muzzle.anim.duration = min(.15, sp['cd'])
            muzzle.follow_actor = 'player'
            muzzle.offset_x, muzzle.offset_y = muzzle.x - p.x, muzzle.y - p.y
        self.audio.play_event(p.form + '_release', .78)
        offset = min(20, math.dist((p.x, p.y - p.size[1] * .62), target.rect().center) * .5) if target else 20
        ox, oy = p.x + d[0] * offset, p.y - p.size[1] * .62 + d[1] * offset
        self.pshots.append(dict(x=ox, y=oy, vx=d[0] * sp["speed"], vy=d[1] * sp["speed"], dmg=sp["dmg"], r=sp["r"],
                                col=sp["col"], pierce=sp.get("pierce", False), grav=sp.get("grav", 0), burn=sp.get("burn", False),
                                freeze=sp.get("freeze", 0), chain=sp.get("chain", False), heavy=sp.get("heavy", False),
                                life=1.4, remaining=SHOT_RANGE[p.form] - offset, hit=set(), form=p.form))
        p.cd["shoot"] = sp["cd"]

    def melee_box(self, reach):
        p = self.p
        w, h = p.size
        x0 = p.x - (w // 2 if p.face > 0 else reach)
        return pygame.Rect(int(x0), int(p.y - h * 1.1), int(reach + w // 2), int(h * 1.2))

    def begin_action(self, action, duration):
        if self.practice_mode:
            key = {'attack': 'melee', 'skill': 'special'}.get(action, action)
            self.practice_tried.add((self.p.form, key))
        self.anim_action = action
        self.anim_action_t = self.action_duration = duration
        self.pending_melee = None

    def action_frame(self):
        count = SPRITE_FRAME_COUNTS["attack" if self.anim_action == "dash" else self.anim_action]
        elapsed = 1 - self.anim_action_t / self.action_duration
        return min(count - 1, int(count * elapsed + 1e-9))

    def do_melee(self, reach=None, dmg=None, cd=None, shake=None, heavy=None):
        self.begin_action("attack", .34)
        p = self.p
        target = self.aim_target(reach or MELEE[p.form][0] + 16)
        if target:
            p.face = 1 if target.x >= p.x else -1
        self.sprites.set_action("player", p.form, "melee", face=p.face, force=True, duration=.34)
        self.sprites.spawn_skill_fx(p.form, "melee", p.x, p.y, p.size[1], p.face)
        self.audio.play_skill(p.form, "melee")
        r, d, c, sh, hv, bn, fz, shock = MELEE[p.form]
        reach, dmg = reach or r, dmg or d
        if p.rampage > 0: dmg *= 1.5
        sh = sh if shake is None else shake
        p.cd["melee"] = cd or c
        self.pending_melee = (reach, dmg, sh, hv if heavy is None else heavy, bn, fz, shock)

    def melee_contact(self):
        p = self.p
        reach, dmg, sh, heavy, bn, fz, shock = self.pending_melee
        self.pending_melee = None
        box = self.melee_box(reach)
        hit = False
        for e in self.enemies:
            if e.hp > 0 and box.colliderect(e.rect()) and self.visible(e):
                hit = True
                self.damage_enemy(e, dmg, heavy=heavy, burn=bn, freeze=fz, chain=shock, knock=40)
                if self.victory: return
        self.ebullets = [b for b in self.ebullets if not box.collidepoint(b["x"], b["y"])]
        col = FORMS[p.form]["col"]
        self.arcs.append([box.centerx - p.face * reach * .4, box.centery, box.centerx + p.face * reach * .5, box.centery, .12, col])
        if hit:
            self.burst(box.centerx + p.face * reach * .3, box.centery, col, 10, 220)
            self.shake = max(self.shake, sh)

    def do_special(self):
        if self.practice_mode and self.p.form == 'feedback':
            self.p.charge = 100
        self.begin_action("skill", .78)
        p, f = self.p, self.p.form
        if f in ('swampfire', 'bigchill', 'feedback'):
            target = self.aim_target({'swampfire': 190, 'bigchill': 210, 'feedback': 340}[f])
            d = self.shot_vector(target, 900) if target else (p.face, 0)
        self.sprites.set_action("player", f, "special", face=p.face, force=True, duration=.78)
        self.sprites.spawn_skill_fx(f, "special", p.x, p.y, p.size[1], p.face)
        self.audio.play_event(f + '_charge')
        self.release_cue = (self.t + .16, f)
        self.cooldown_form = f
        face = p.face
        if f == "human":
            self.reveal_until, self.pulse_r, p.cd["special"] = self.t + 4, 1.0, 6.0
            self.say("RADAR: Alien ẩn và điểm yếu đã lộ!", 1.6)
        elif f == "swampfire":
            p.cd["special"] = 3.5
            for e in self.enemies:
                if e.hp > 0 and 0 < (e.x - p.x) * face < 190 and abs(e.y - p.y) < 130:
                    self.damage_enemy(e, 3, burn=True, knock=30)
            self.arcs.append([p.x, p.y - 40, p.x + face * 190, p.y - 30, .25, (80, 200, 80)])
            self.burst(p.x + face * 180, p.y - 30, (80, 220, 90), 14, 200, "leaf")
        elif f == "humungousaur":
            p.rampage, p.cd["special"] = 5.0, 9.0
            self.shake, self.flash, self.flash_col = 12, .4, (255, 160, 80)
            self.say("CUỒNG NỘ!", 1.2)
        elif f == "bigchill":
            p.cd["special"] = 5.0
            for e in self.enemies:
                if e.hp > 0 and 0 < (e.x - p.x) * face < 210 and abs(e.y - p.y) < 160:
                    self.damage_enemy(e, 1, freeze=3.0)
            for _ in range(30):
                self.parts.append(dict(x=p.x + face * 20, y=p.y - 40, vx=face * random.uniform(150, 270), vy=random.uniform(-70, 70),
                                       life=.7, max=.7, col=(200, 240, 255), shape="shard", size=5))
        elif f == "feedback":
            if p.charge < 20:
                self.say("Chưa đủ điện! Mở bàn tay để hấp thụ đạn Alien.", 1.8)
                p.cd["special"] = .5
                return
            c = p.charge
            self.pshots.append(dict(x=p.x + d[0]*20, y=p.y - p.size[1]*.62 + d[1]*20, vx=d[0]*900, vy=d[1]*900, dmg=4 + c * .12, r=18 + c * .2,
                                    col=(255, 255, 120), pierce=True, grav=0, burn=False, freeze=0, chain=True, heavy=True,
                                    life=.8, remaining=320, hit=set(), form="feedback"))
            p.charge, p.cd["special"] = 0, 2.0
            self.shake = 8
        elif f == "waybig":
            p.cd["special"] = 7.0
            for e in self.enemies:
                if e.hp > 0 and math.hypot(e.x - p.x, e.y - p.y) < 240:
                    self.damage_enemy(e, 6, heavy=True, knock=60)
            self.ebullets = [b for b in self.ebullets if math.hypot(b["x"] - p.x, b["y"] - p.y) > 240]
            self.pulse_r, self.shake, self.flash, self.flash_col = 1.0, 22, .5, (255, 255, 255)
        elif f == "alienx":
            self.timestop, p.cd["special"] = 4.0, 10.0
            self.say("THỰC TẠI NGỪNG LẠI!", 1.5, True)

    def do_dash(self):
        self.begin_action("dash", .30)
        p, f = self.p, self.p.form
        self.sprites.set_action("player", f, "dash", face=p.face, force=True, duration=.30)
        self.sprites.spawn_skill_fx(f, "dash", p.x, p.y, p.size[1], p.face)
        self.audio.play_skill(f, "dash")
        face = p.face
        if f == "swampfire":
            self.pshots.append(dict(x=p.x + face * 30, y=p.y - 14, vx=face * 380, vy=0, dmg=3, r=20, col=(255, 120, 30), pierce=True,
                                    grav=0, burn=True, freeze=0, chain=False, heavy=False, life=1.2, remaining=220, hit=set(), form="wave"))
            p.cd["dash"] = 2.0
        elif f == "waybig":
            self.pending_melee = (180, 8, 16, True, False, 0, False)
            p.cd["melee"] = .8
            p.cd["dash"] = 2.0
        elif f == "alienx":
            nx = clamp(p.x + face * 320, 30, LEVEL_W - 30)
            self.burst(p.x, p.y - 40, (255, 70, 90), 18, 220)
            for _ in range(30):
                s = pygame.Rect(int(nx - 20), int(p.y - 80), 40, 80)
                if not any(s.colliderect(r) for r in self.level.solids()): break
                nx -= face * 20
            p.x = nx
            p.inv = .3
            self.burst(p.x, p.y - 40, (255, 255, 255), 18, 220)
            p.cd["dash"] = 1.2
        else:
            kind = {"humungousaur": "ram", "feedback": "zap"}.get(f, f)
            p.dash_t, p.dash_kind, p.dash_hit = .22, kind, set()
            p.cd["dash"] = 1.2

    # ---------- biến hình ----------
    def start_transform(self, form):
        self.pending_melee = None
        self.trans = dict(form=form, t=0.0, dur=1.7, swapped=False, out=False)
        self.p.energy = 0
        self.p.guard = None
        self.sprites.spawn_transform_fx(self.p.x, self.p.y)
        self.audio.play_transform()
        self.say(FORMS[form]["vn"].upper() + "!", 1.7, True)

    def start_revert(self):
        self.pending_melee = None
        self.trans = dict(form="human", t=0.0, dur=.9, swapped=False, out=True)
        self.say("Omnitrix hết năng lượng...", 1.2)

    def update_trans(self, dt):
        tr, p = self.trans, self.p
        tr["t"] += dt
        pr = tr["t"] / tr["dur"]
        form = tr["form"]
        cx, cy = p.x, p.y - p.size[1] / 2
        if not tr["out"]:
            self.emit_trans(form, cx, cy, pr, dt)
        if not tr["swapped"] and pr >= (0.4 if tr["out"] else 0.5):
            tr["swapped"] = True
            p.form, p.rampage, p.charge = form, 0, 0
            self.audio.play_form(form, play_form)
            p.form_t = FORMS[form]["dur"]
            if not tr["out"]:
                p.hp = min(100, p.hp + 15)
            self.flash, self.flash_col = 1.0, ((255, 70, 70) if tr["out"] else FORMS[form]["col"] if form != "bigchill" else (210, 240, 255))
            self.shake = max(self.shake, 18 if form in ("waybig", "humungousaur") and not tr["out"] else 6)
            self.burst(cx, cy, FORMS[form]["col"], 40, 340, life=.9)
        if pr >= 1:
            self.trans = None

    def emit_trans(self, form, cx, cy, pr, dt):
        n = max(1, int(dt * 90))
        for _ in range(n):
            a = random.random() * 6.28
            if form == "swampfire":
                r = 20 + pr * 70
                self.parts.append(dict(x=cx + math.cos(a + pr * 12) * r, y=cy + math.sin(a + pr * 12) * r * .9, vx=0, vy=-120,
                                       life=.7, max=.7, col=random.choice(((255, 150, 30), (255, 220, 80), (70, 190, 80))),
                                       shape=random.choice(("flame", "leaf")), size=7))
            elif form == "humungousaur":
                self.parts.append(dict(x=cx + random.uniform(-90, 90), y=GROUND_Y, vx=random.uniform(-120, 120), vy=random.uniform(-260, -60),
                                       life=.8, max=.8, col=random.choice(((150, 120, 90), (200, 170, 130))), shape="dot", size=6))
            elif form == "bigchill":
                self.parts.append(dict(x=cx + math.cos(a) * 20, y=cy + math.sin(a) * 20, vx=math.cos(a) * 240, vy=math.sin(a) * 240,
                                       life=.8, max=.8, col=random.choice(((220, 245, 255), (150, 215, 255))), shape="shard", size=6))
            elif form == "feedback":
                if random.random() < .5:
                    self.arcs.append([cx, cy, cx + math.cos(a) * random.uniform(80, 400), cy + math.sin(a) * random.uniform(80, 300), .08, random.choice(((255, 255, 90), (90, 255, 150)))])
            elif form == "waybig":
                self.parts.append(dict(x=cx + math.cos(a) * 30, y=cy + math.sin(a) * 30, vx=math.cos(a) * 420, vy=math.sin(a) * 420,
                                       life=.9, max=.9, col=(255, 255, 255), shape="star", size=6))
            elif form == "alienx":
                self.parts.append(dict(x=cx + math.cos(a) * 160, y=cy + math.sin(a) * 160, vx=-math.cos(a) * 190 + math.sin(a) * 90,
                                       vy=-math.sin(a) * 190 - math.cos(a) * 90, life=.8, max=.8,
                                       col=random.choice(((255, 60, 80), (255, 255, 255), (130, 20, 60))), shape="star", size=5))

    # ---------- cập nhật chính ----------
    def release_camera(self):
        self.hud_guard = False
        self.arm_t = self.select_t = self.sel_hold = self.hold_start = 0.0
        self.wait_release = self.pinch_used = False
        self.gate_hold = self.gas_hold = 0.0
        self.prev_rg = 'NONE'
        self.sel_form = self.pending_melee = self.p.guard = None
        self.p.dash_t = self.p.vx = 0.0
        self.p.moving = False
        if self.p.form == 'bigchill': self.p.vy = 0.0

    def _start_memory(self, index):
        from v41_memories import MemoryScene
        clues = int(self.story.lamp_answered) + (int(self.story.clue) if index else 0)
        self.memory = MemoryScene(index, self.crew, clues)
        self.release_camera()
        self.input_ctrl.reset_holds()
        self.audio.play_event('knock_mystery', .7)
        self.audio.play_voice(self.memory.voice_key)

    def _finish_memory(self):
        scene, self.memory = self.memory, None
        if self.audio.mixer_ok and pygame.mixer.get_init():
            pygame.mixer.Channel(2).fadeout(120)
        key = f'memory_{scene.index}'
        if key not in self.story.seen:
            self.story.seen.append(key)
            self.story._log(*(f'{who} · {line}' for who, line in scene.lines))
        self.zones.finish(self, scene.index)

    def _update_route(self, dt):
        # Each relay is armed on approach. Old saves already past the area
        # stay playable, including when returning to a deferred pod.
        if (self.repair or self.story.arena or self.story.return_to is not None
                or self.trans or self.p.hp <= 0 or self.mode != 'play'):
            return
        seen = self.story.seen
        if self.relay is None:
            for i, start in enumerate((1500, 3480)):
                if (self.chapter <= i and start <= self.p.x < start + 135
                        and f'relay_{i}_0' not in seen):
                    from v41_relay import Relay
                    self.relay = Relay(i)
                    seen.append(f'relay_{i}_0')
                    self.checkpoint = max(start, self.checkpoint)
                    self.audio.play_event('power_progress')
                    self.save_current_checkpoint()
                    break
        if self.relay:
            r = self.relay
            if self.timestop > 0 or not r.tick(self, dt, Enemy):
                return
            from v41_relay import Relay
            seen.append(f'relay_{r.index}_{r.step+1}')
            self.p.hp = min(100., self.p.hp + (12 if r.step == 2 else 6))
            self.p.inv = max(self.p.inv, 1.)
            self.burst(r.target_x, GROUND_Y - 42, (92, 241, 216), 26, 170)
            self.audio.play_event('linh_power_complete', .8)
            self.checkpoint = max(self.checkpoint, r.target_x)
            self.relay = Relay(r.index, r.step + 1) if r.step < 2 else None
            self.save_current_checkpoint()
        if 'relay_0_3' in seen and 'memory_0' not in seen:
            self._start_memory(0)
        elif 'relay_1_3' in seen and 'memory_1' not in seen and self.p.x >= 4350:
            self._start_memory(1)

    def update(self, dt, s):
        with self.save_mgr.batch_defeats():
            self._update_frame(dt, s)

    def _update_frame(self, dt, s):
        if self.memory:
            self.audio.update_mix(dt, 0., 0, True)
            beat = self.memory.beat
            if self.memory.tick(dt):
                self._finish_memory()
            elif self.memory.beat != beat:
                self.audio.play_voice(self.memory.voice_key)
            return
        if self.mode == 'ending' and self.ending_scene:
            self.audio.update_mix(dt, 0., 0, True)
            if self.ending_scene.tick(dt):
                self.ending_scene = None
                self.mode, self.v41_screen = 'win', 'result'
                self.audio.play_result(True)
            return
        self.caption_time = max(0., self.caption_time - dt)
        self.notice_time = max(0., self.notice_time - dt)
        quiet = self.paused or self.show_journal or self.story_prompt or self.mode != 'play'
        nearest = min((abs(e.x-self.p.x) for e in self.enemies if e.hp > 0), default=W)
        phase = self.boss.phase if self.boss and self.boss.hp > 0 else 0
        self.audio.update_mix(dt, 1. if self.repair else clamp((520-nearest)/400, 0., 1.), phase, bool(quiet))
        if self.show_journal or self.hands_practice:
            return
        if self.practice_mode and s.get('aim_mouse') and (s['aim_mouse'][1] <= 134 or s['aim_mouse'][1] >= 455):
            s = dict(s, aim_mouse=None)
        if self.ui_click_held and isinstance(self.inp, MouseInput):
            s = dict(s, rg='NONE' if s['rg'] == 'GUN' else s['rg'], aim_mouse=None)
            if not pygame.mouse.get_pressed()[0]:
                self.ui_click_held = False
                self.inp.mouse_active_until = 0
        if self.hud_guard:
            self.hud_guard = bool(pygame.mouse.get_pressed()[0])
            if self.hud_guard:
                s = dict(s, rg='OPEN', has_R=True)
        if self.v41_screen == 'settings':
            return
        if self.story_prompt and self.story_prompt['key'] == 'intro':
            self.intro_elapsed += dt
            self.audio.update_intro(self.intro_elapsed)
        elif self.v41_mode and self.mode == 'menu' and self.v41_screen == 'lobby':
            self.audio.update_knock_cue(dt)
        if s.get('warning') and not s.get('kb_active'):
            self.release_camera()
        keys = pygame.key.get_pressed()
        pause_key = keys[pygame.K_ESCAPE] or keys[pygame.K_p]
        if not self.v41_mode and pause_key and not self.pause_key_down and self.mode == "play" and self.story_prompt is None:
            self.paused = not self.paused
        self.pause_key_down = pause_key
        if self.story_prompt is not None:
            # Freeze world, gas, cooldowns, AI, physics and pending attacks while choice is open.
            self.msg_t = max(0.0, self.msg_t - dt)
            return
        if self.paused and self.mode == "play":
            if keys[pygame.K_r]:
                if self.practice_mode:
                    self.paused = False
                    self.practice_action('practice_reset')
                elif not self.v41_mode or not self.load_saved_checkpoint():
                    self.reset(); self.mode = "play"
            elif keys[pygame.K_m]:
                self.save_mgr.end_replay()
                self.practice_mode = self.save_mgr.practice_mode = False
                self.paused = False; self.mode = "menu"
                if self.v41_mode: self.v41_screen = "lobby"
            return
        if self.mode != "play":
            self.msg_t = max(0.0, self.msg_t - dt)
            held = (self.inp.name == "WEBCAM" and s["both_fists"])
            self.hold_start = self.hold_start + dt if held else 0
            if self.hold_start > 1.0 or (not self.v41_mode and pygame.key.get_pressed()[pygame.K_RETURN]):
                self.save_mgr.end_replay()
                self.reset()
                self.mode = "play"
                if self.v41_mode:
                    self.mode, self.v41_screen = 'menu', 'intro'
                    self.open_story_prompt('intro')
            return
        p = self.p
        previous_x = p.x
        if self.practice_mode:
            dt *= self.practice_speed
            s = self.practice_tick(dt, s)
        self.t += dt
        if self.release_cue and self.t >= self.release_cue[0]:
            self.audio.play_event(self.release_cue[1] + '_release')
            self.release_cue = None
        self.checkpoint_timer = max(0., self.checkpoint_timer-dt)
        self.lamp_flash = max(0., self.lamp_flash-dt)
        if self.v41_mode and not self.practice_mode:
            action = self.nearby_action()
            contact = action[0] if action else None
            if contact and contact != self.contact_id:
                self.audio.play_sfx('focus', .55)
            self.contact_id = contact
        self.jammer_cd = max(0.0, self.jammer_cd - dt)
        self.knock_flash = max(0, self.knock_flash - dt)
        if self.radio_t > 0:
            self.knock_pattern = [(delay - dt, echo) for delay, echo in self.knock_pattern]
            while self.knock_pattern and self.knock_pattern[0][0] <= 0:
                _, echo = self.knock_pattern.pop(0)
                self.audio.play_sfx('echo' if echo else 'glass', .8)
                self.knock_flash = .25 if echo else 0
                self.sound_caption, self.caption_time = ('Tiếng gõ vọng lại' if echo else 'Cộc!'), .85
            self.radio_t -= dt
            if self.radio_t <= 0:
                self._pop_next_radio()
        self.anim_action_t = max(0.0, self.anim_action_t - dt)
        self.msg_t = max(0, self.msg_t - dt)
        self.shake = max(0, self.shake - dt * 30)
        self.flash = max(0, self.flash - dt * 2.2)
        self.pulse_r = self.pulse_r + dt * 2.2 if self.pulse_r else 0
        if self.pulse_r > 3: self.pulse_r = 0
        if self.story.scan:
            self.scan_pulse_t += dt
            if self.scan_pulse_t >= 3.5:
                self.scan_pulse_t = 0.0
                self.reveal_until = max(self.reveal_until, self.t + 1.5)
        if self.end_t > 0:
            self.end_t -= dt
            if self.end_t <= 0:
                if self.v41_mode and not self.story.signal:
                    self._start_memory(2)
                else:
                    self.mode = "win"
                    if self.v41_mode:
                        self.v41_screen = "result"
        elif self.trans:
            self.update_trans(dt)
            self.update_world(dt * 0.1, s)
        else:
            self.handle_player(dt, s)
            if not self.story_prompt and not self.memory:
                self.update_world(dt, s)
            if self.v41_mode and not self.practice_mode and not self.victory and not self.story_prompt:
                self._update_route(dt)
                lines = self.story.travel(p.x) if not self.memory else []
                if lines:
                    self.story_pages.append(lines)
                    if not self.radio_lines:
                        self._pop_next_radio()
        if self.repair and not self.story_prompt:
            if self.repair.hp <= 0:
                self.last_damage_cause = 'escort'
                self.mode, self.v41_screen = 'lose', 'result'
                self.audio.play_result(False)
            elif self.repair.elapsed >= self.repair.duration and p.hp > 0:
                self.repair = None
                for e in self.enemies:
                    if getattr(e, 'raider', False):
                        self.sprites.remove_actor(e.uid)
                self.enemies = [e for e in self.enemies if not getattr(e, 'raider', False)]
                self.burst(Repair.x, GROUND_Y-40, (99,255,210), 32, 180)
                self.audio.play_event('linh_power_complete')
                self.story_pages = self.story.finish_repair()
                self._pop_next_radio()
                # The rescue defense is a one-time beat. Once Linh is safe,
                # move the checkpoint beyond her pod so a later death does
                # not replay the completed encounter.
                self.checkpoint = max(self.checkpoint, Repair.x + 150)
                self.save_current_checkpoint()
        if self.boss and self.boss.phase == 2 and self.story.lamp_answered and not self.lamp_used:
            self.lamp_used = True
            self.reveal_until = max(self.reveal_until, self.t + 4.)
            self.audio.play_sfx('jammer')
            self.burst(self.boss.x, self.boss.y-60, (110,255,232), 35, 230)
            self.say('An đã bắt được tín hiệu! Giáp hở 4 giây.', 2.4)
        # Advance V4.1 sprites & FX with real dt (smooth, jitter-free)
        if self.v41_mode:
            act_p = "special" if self.trans else (
                "guard" if p.guard else (
                    {"attack": "melee", "skill": "special"}.get(self.anim_action, self.anim_action)
                    if self.anim_action_t > 0 else ("run" if p.moving else "idle")
                )
            )
            if self.practice_mode and self.preview in ('hit', 'death', 'idle', 'jump'):
                act_p = self.preview
            if not self.trans and not p.on_ground and not (self.practice_mode and self.preview) and act_p in ('idle', 'run'):
                act_p = 'jump'
            self.sprites.ensure_actor("player", p.form, act_p, p.face)
            self.sprites.set_action("player", p.form, act_p, face=p.face)
            self.sprites.advance_actor("player", dt, dx=abs(p.x - previous_x) if act_p == "run" else None, blocked=not p.moving)
        for e in self.enemies:
            act_e = e.anim_state if e.anim_state in ("attack", "lunge", "summon", "hit") else ("move" if abs(e.dx) > 0.2 or e.kind == "flyer" else "idle")
            self.sprites.ensure_actor(e.uid, e.kind, act_e, e.face)
            self.sprites.set_action(e.uid, e.kind, act_e, face=e.face)
            self.sprites.advance_actor(e.uid, dt, dx=abs(e.dx) if act_e == "move" and e.kind != "flyer" else None)
            if e.anim_state in ("attack", "lunge", "summon") and self.sprites.ensure_actor(e.uid, e.kind).anim.done:
                e.anim_state = "idle"
        for fx_i in range(len(self.followers)):
            cid = f"crew_{fx_i}"
            self.sprites.ensure_actor(cid, "crew", "run" if p.moving else "idle", p.face)
            fixing = self.repair and self.followers[fx_i] == Repair.x
            self.sprites.set_action(cid, "crew", "run" if p.moving and not fixing else "idle", face=p.face)
            self.sprites.advance_actor(cid, dt, dx=abs(p.vx) * dt if p.moving else 0.0)
        self.sprites.update_fx(dt, {'player': (p.x, p.y)})
        for de in self.dead_enemies:
            de["t"] -= dt
            self.sprites.advance_actor(de["uid"], dt)
            if de['t'] <= 0:
                self.sprites.remove_actor(de['uid'])
        self.dead_enemies = [de for de in self.dead_enemies if de["t"] > 0]
        # hạt / tia
        for q in self.parts:
            q["x"] += q["vx"] * dt
            q["y"] += q["vy"] * dt
            q["vy"] += (60 if q["shape"] in ("dot", "shard") else -40 if q["shape"] == "flame" else 0) * dt
            q["life"] -= dt
        self.parts = [q for q in self.parts if q["life"] > 0]
        self.arcs = [[a, b, c, d, l - dt, col] for a, b, c, d, l, col in self.arcs if l > dt]
        if self.practice_mode:
            self.cam = 0.0
            return
        # camera
        target = clamp(p.x - W * .4, 0, LEVEL_W - W)
        if self.level.boss_active: target = LEVEL_W - W
        if self.repair: target = Repair.x - W / 2
        self.cam += (target - self.cam) * min(1, dt * 8)
        self.cam = self.zones.camera(self, self.cam)
        # chương
        ch = max(i for i, x in enumerate(CHAPTER_X) if p.x >= x)
        ch = max(ch, self.chapter)
        if ch != self.chapter:
            self.chapter = ch
            if not self.v41_mode or self.checkpoint < CHAPTER_X[ch] or not self.checkpoint:
                self.checkpoint = CHECKPOINTS[ch]
                if self.v41_mode:
                    self.save_current_checkpoint()
            self.audio.play_chapter_bgm(ch)
            self.say(CHAPTER_NAMES[ch], 2.5, True)
        if (self.v41_mode and not self.story_prompt and self.mode == 'play' and p.on_ground
                and 2190 <= p.x <= 2300 and self.checkpoint < 2240):
            self.checkpoint = 2240
            self.save_current_checkpoint()
        if p.hp <= 0 and self.mode == "play" and not self.victory:
            self.mode = "lose"
            if self.v41_mode:
                self.v41_screen = "result"
            self.audio.play_result(False)

    def handle_player(self, dt, s):
        if self.zones.tick(self, dt, s):
            return
        if self.victory: return
        p, lv = self.p, self.level
        # Avoid adding an entire frame to cooldowns that end on this tick.
        for k in p.cd:
            p.cd[k] = 0.0 if p.cd[k] <= dt + 1e-9 else p.cd[k] - dt
        if self.cooldown_form and p.cd['special'] == 0:
            if p.form == self.cooldown_form:
                self.audio.play_event(p.form + '_cooldown', .8)
            self.cooldown_form = None
        p.inv = max(0, p.inv - dt)
        p.rampage = max(0, p.rampage - dt)
        self.timestop = max(0, self.timestop - dt)
        if p.form != "human" and not self.practice_mode:
            p.form_t -= dt
            if p.form_t <= 0:
                self.start_revert()
                return
        fast = self.inp.name != "WEBCAM"
        kb_fast = fast or (s.get('kb_fingers', -1) in FINGER_FORM)
        # --- chọn dạng khi Omnitrix đầy ---
        ready = (p.form == "human" and p.energy >= 100) or self.practice_mode
        self.select_cd = max(0, self.select_cd - dt)
        if s.get('managed_wheel'):
            self.arm_t, self.wait_release = 0., True
        elif (fast and not self.select_t) or not ready or (s.get("warning") and not kb_fast):
            self.arm_t = self.select_t = 0.0
            self.wait_release = False
        elif self.select_t > 0:
            self.select_t = max(0, self.select_t - dt)
            if s["lg"] != "PINCH": self.wait_release = False
            if not self.select_t: self.select_cd = 1.0
        elif not self.select_cd:
            self.arm_t = self.arm_t + dt if s["lg"] == "PINCH" else 0
            if self.arm_t >= (.7 if self.v41_mode else .5) - 1e-9:
                self.select_t, self.arm_t, self.wait_release = 4.0, 0, True
        selecting = self.select_t > 0 and not self.wait_release
        f = s["fingers"] if kb_fast or (selecting and s["rg"] == "PINCH") else -1
        special = (kb_fast or selecting) and (s["both_fists"] or s["objects"] & KEY_OBJECTS)
        if special: f = 6
        if ready and f in FINGER_FORM:
            self.sel_hold = self.sel_hold + dt if self.sel_form == f else dt
            self.sel_form = f
            if self.sel_hold >= (.9 if special and not kb_fast else .12 if kb_fast else .7) - 1e-9:
                self.sel_hold = self.select_t = 0.0
                self.select_cd = 1.0
                if self.practice_mode:
                    if FINGER_FORM[f] != p.form:
                        self.practice_switch(FINGER_FORM[f])
                else:
                    self.start_transform(FINGER_FORM[f])
                return
        else:
            self.sel_hold = 0.
            if not s.get('managed_wheel'):
                self.sel_form = None
        if self.select_t or self.arm_t:
            s = dict(s, move=0, jump=False, rg="NONE", r_swipe=False, aim_vec=None, objects=set())
        if s.get("warning") and not s.get("kb_active"):
            self.release_camera()
        # --- hướng ngắm / quay mặt ---
        av = s["aim_vec"]
        if av is None and s["aim_mouse"]:
            sx = p.x - self.cam
            av = quantize8(s["aim_mouse"][0] - sx, s["aim_mouse"][1] - (p.y - p.size[1] * .6))
        if av:
            p.aim = av
            if abs(av[0]) > .1: p.face = 1 if av[0] > 0 else -1
        elif s["move"]:
            p.face = 1 if s['move'] > 0 else -1
            p.aim = (p.face, 0.0)
        if self.v41_mode and (self.pending_melee or s['rg'] == 'GUN'):
            target = self.aim_target(self.pending_melee[0] + 16 if self.pending_melee else None)
            if target:
                p.face = 1 if target.x >= p.x else -1
        if p.aim[0] and p.aim[0] * p.face < 0 and abs(p.aim[0]) > .1:
            p.aim = (p.face, p.aim[1])
        fm = FORMS[p.form]
        # --- phòng thủ ---
        rg = s["rg"] if s["has_R"] else "NONE"
        want = (rg == 'OPEN' or (self.repair and s.get('cover_linh'))) and p.dash_t <= 0
        if p.guard_lock and p.guard_left > 1.0: p.guard_lock = False
        if want and not p.guard_lock and p.guard_left > 0:
            if self.practice_mode and not p.guard:
                self.practice_tried.add((p.form, "guard"))
                self.sprites.spawn_skill_fx(p.form, 'guard', p.x, p.y, p.size[1], p.face)
                self.audio.play_skill(p.form, 'guard')
            p.guard = GUARD[p.form]
            p.guard_left -= dt
            if p.guard_left <= 0: p.guard_lock = True
        else:
            p.guard = None
            p.guard_left = min(2.5, p.guard_left + dt * .8)
        if p.guard == "regen": p.hp = min(100, p.hp + 7 * dt)
        if p.guard == "armor" and False: pass
        # --- chiêu ---
        if self.pending_melee:
            contact = 4 if p.form == "human" else 5
            if self.action_frame() >= contact:
                # Keep the contact pose for this draw even if a slow tick skipped it.
                if self.action_frame() > contact:
                    self.anim_action_t = self.action_duration * (1 - contact / 8)
                self.melee_contact()
                if self.victory: return
            rg = "NONE"
            s = dict(s, r_swipe=False)
        if rg == "GUN" and p.cd["shoot"] <= 0 and p.dash_t <= 0: self.do_fire()
        if rg == "FIST" and p.cd["melee"] <= 0 and p.dash_t <= 0: self.do_melee()
        if rg == "V" and self.prev_rg != "V" and p.cd["special"] <= 0: self.do_special()
        if s["r_swipe"] and p.cd["dash"] <= 0: self.do_dash()
        if s['rg'] != 'PINCH': self.pinch_used = False
        if not self.practice_mode and rg == "PINCH" and not self.pinch_used:
            # Priority 1: Crew cryo pods
            acted = False
            for i, cx in enumerate(CREW_X):
                if not self.crew[i] and abs(p.x - cx) < 120:
                    self.pinch_used = True
                    acted = True
                    if self.v41_mode:
                        self.open_story_prompt(STORY_PODS[i])
                    else:
                        self.story.choose(STORY_PODS[i], 0)
                        self.crew[i] = True
                        self.followers.append(cx)
                        p.hp = min(100, p.hp + 20)
                        if p.form == "human": p.energy = min(100, p.energy + 50)
                        self.score += 500
                        self.burst(cx, GROUND_Y - 40, (120, 220, 255), 24, 240)
                        self.audio.play_rescue()
                        self.say(f"Đã cứu phi hành đoàn {sum(self.crew)}/3!", 2)
                    break
            # Priority 2: Boss jammer panel (x=4720)
            if not acted and self.boss and self.boss.hp > 0 and abs(p.x - JAMMER_X) < 110 and self.jammer_cd <= 0:
                self.pinch_used = True
                acted = True
                self.jammer_cd = 8.0
                self.reveal_until = max(self.reveal_until, self.t + 3.5)
                self.boss.lunge = 0.0
                self.boss.telegraph = 0.0
                self.boss.cd2 = 3.5
                self.burst(JAMMER_X, GROUND_Y - 50, (120, 255, 220), 22, 220)
                self.audio.play_sfx('jammer')
                self.say("Bảng gây nhiễu kích hoạt! Giáp Hoàng hậu hở 3,5 giây!", 2.5)
            if not acted and self.at_lamp():
                self.pinch_used = acted = True
                self.story_pages = [self.story.answer_lamp()]
                self._pop_next_radio()
                self.lamp_flash = 2.5
                self.audio.play_event('lamp_reply')
                self.burst(LAMP_X, GROUND_Y-68, (255,222,98), 25, 190)
                self.checkpoint = LAMP_X
                self.save_current_checkpoint()
            # Priority 3: Power panel (x=2400)
            if not acted and self.v41_mode and self.at_power_panel():
                self.pinch_used = True
                acted = True
                self.open_story_prompt("power")
        self.prev_rg = rg
        if self.victory or self.story_prompt: return
        # --- vật thể thật ---
        ob = s["objects"]
        self.object_heal_cd = max(0.0, self.object_heal_cd - dt)
        self.object_latches.intersection_update(ob)
        kb_use = fast or bool(s.get("kb_active"))
        if ob & KEY_OBJECTS and p.hp < 100 and self.object_heal_cd <= 0:
            healed = min(25.0, 100.0 - p.hp)
            p.hp += healed
            self.object_heal_cd = 8.0
            self.object_latches.update(ob & KEY_OBJECTS)
            self.burst(p.x, p.y - 42, (90, 255, 145), 18, 150)
            self.audio.play_sfx('oxygen')
            self.say(f"Điện thoại kích hoạt bộ cứu thương: +{int(healed)} HP!", 2.0)
        if not lv.gate_open and abs(p.x - GATE_X) < 280:
            unlock = ob & GATE_OBJECTS or (not kb_use and rg == "PINCH" and not self.pinch_used)
            if kb_use and self.v41_mode and rg == "PINCH" and abs(p.x - GATE_X) < 140:
                self.open_story_prompt("gate")
                unlock = False
            self.gate_hold = self.gate_hold + dt if unlock else 0
            if self.gate_hold >= 1.0 - 1e-9:
                if self.v41_mode and not self.story.gate_open:
                    self.open_story_prompt("gate")
                    self.gate_hold = 0
                else:
                    self.story.choose("gate", 0)
                    lv.gate_open = True
                    self.pinch_used = rg == 'PINCH'
                    self.burst(GATE_X + 13, GROUND_Y - 80, (120, 255, 200), 40, 300)
                    self.audio.play_door()
                    self.say("Cửa đã mở!", 2)
        else:
            self.gate_hold = 0
        if self.story_prompt:
            return
        in_gas = GAS[0] < p.x < GAS[1]
        station = (OXY_STATION[0] <= p.x <= OXY_STATION[1]) or (OXY_STATION_V41[0] <= p.x <= OXY_STATION_V41[1])
        use_station = station and not kb_use and rg == 'PINCH' and not self.pinch_used
        use_station_key = station and kb_use and rg == 'PINCH' and not self.pinch_used
        bottle_detected = bool(ob & OXY_OBJECTS) and not bool(self.object_latches & OXY_OBJECTS)
        self.gas_hold = self.gas_hold + dt if use_station or use_station_key else 0
        if self.gas_hold >= .6 - 1e-9 or use_station_key or (bottle_detected and self.mask_t <= 0):
            if self.mask_t <= 0 and self.v41_mode:
                self.audio.play_sfx('oxygen')
                self.say('Đã lấy oxy. Vượt qua vùng khí độc!', 1.8)
            self.mask_t = 12.0 if self.story.fan else 8.0
            if bottle_detected:
                self.object_latches.update(ob & OXY_OBJECTS)
            if use_station or use_station_key: self.pinch_used = True
        if in_gas:
            if self.mask_t <= 0 and p.form not in ("alienx",) and p.guard != "ghost":
                p.hp -= (1.5 if self.story.fan else 4.0) * dt
                self.last_damage_cause = "gas"
        self.mask_t = max(0, self.mask_t - dt)
        # --- vật lý ---
        spd = fm["spd"] * (1.15 if p.rampage > 0 else 1)
        tvx = s["move"] * spd
        solids = lv.solids()
        dash_start = None
        if p.dash_t > 0:
            p.dash_t -= dt
            p.vx = p.face * 900
            p.inv = max(p.inv, .05)
            if p.dash_kind in ("ram", "zap"):
                dash_start = p.rect()
            self.burst(p.x, p.y - 30, fm["col"], 2, 60)
        else:
            p.vx = lerp(p.vx, tvx, min(1, dt * 12))
        flying = p.form == "bigchill"
        if flying:
            p.vy = lerp(p.vy, s["fly"] * 220, min(1, dt * 8))
            if p.y < 150: p.vy = max(p.vy, 40)
        else:
            p.coyote_t = 0.12 if p.on_ground else max(0.0, p.coyote_t - dt)
            p.jump_buf_t = 0.12 if s["jump"] else max(0.0, p.jump_buf_t - dt)
            if p.jump_buf_t > 0 and p.coyote_t > 0:
                p.vy, p.on_ground, p.coyote_t, p.jump_buf_t = -fm["jump"], False, 0.0, 0.0
            p.vy += (2300 if p.form == "waybig" else 1800) * dt
        w, h = p.size
        x_before_motion = p.x
        if self.practice_mode:
            p.x = clamp(p.x + p.vx * dt, w / 2 + 5, W - w / 2 - 5)
        else:
            p.x = clamp(p.x + p.vx * dt, 20, LEVEL_W - 20)
            self.zones.constrain(self)
            if self.repair:
                p.x = clamp(p.x, Repair.x - 235, Repair.x + 220)
            if self.relay:
                start = (1500, 3480)[self.relay.index]
                p.x = clamp(p.x, start, start + 660)
        r = p.rect()
        for sd in solids:
            if r.colliderect(sd):
                p.x = sd.left - w / 2 if p.vx > 0 else sd.right + w / 2
                p.vx = 0
                r = p.rect()
        distance_moved = abs(p.x - x_before_motion)
        p.anim += distance_moved / max(1.0, fm["spd"])
        # Use actual speed so a short frame does not cut a slow stride back to idle.
        p.moving = distance_moved > max(.05, dt * (10 if p.moving else 16))
        if dash_start is not None:
            # Include both ends of the step, after resolving walls.
            hb = dash_start.union(p.rect()).inflate(30, 10)
            for e in self.enemies:
                if e.hp > 0 and id(e) not in p.dash_hit and hb.colliderect(e.rect()):
                    p.dash_hit.add(id(e))
                    self.damage_enemy(e, 8 if p.dash_kind == 'ram' else 4, heavy=p.dash_kind == 'ram',
                                      chain=p.dash_kind == 'zap', knock=50, hit_set=p.dash_hit)
                    if self.victory: return
        prev = p.y
        p.y += p.vy * dt
        p.on_ground = False
        r = p.rect()
        for sd in solids:
            # Rect truncates positions to pixels. At 60 Hz the first gravity
            # step is only 0.5 px, so colliderect alone alternates jump/run.
            crossed_floor = (p.vy >= 0 and prev <= sd.top <= p.y
                             and r.right > sd.left and r.left < sd.right)
            if crossed_floor or r.colliderect(sd):
                if p.vy >= 0:
                    p.y, p.on_ground = float(sd.top), True
                else:
                    p.y = float(sd.bottom + h)
                p.vy = 0
                r = p.rect()
        if not flying and p.vy >= 0:
            for pf in lv.platforms:
                if prev <= pf.top + 2 and p.y >= pf.top and pf.left - w / 2 < p.x < pf.right + w / 2 and not (s["fly"] == 1 and self.inp.name != "WEBCAM" and False):
                    p.y, p.vy, p.on_ground = float(pf.top), 0, True
        if self.victory: return
        if p.y > H + 200:
            p.hp -= 10
            self.last_damage_cause = "fall"
            p.x, p.y, p.vy, p.inv = float(self.checkpoint), float(GROUND_Y), 0, 1.5
            self.say("Rơi xuống vực! -10 máu", 1.5)
        # Stop at each unopened pod once on first approach. A deferred pod
        # remains interactive, without capturing movement again on the way back.
        if self.v41_mode and not self.practice_mode and not self.story_prompt and not self.story.arena:
            for i, cx in enumerate(CREW_X):
                if abs(p.x - cx) <= 80 and STORY_PODS[i] not in self.story.seen and not self.crew[i]:
                    self.open_story_prompt(STORY_PODS[i])
                    return
            if self.story.power is None and 2380 <= p.x <= 2480 and p.on_ground:
                self.open_story_prompt('power')
                return
        # --- kích hoạt boss ---
        if self.extension:
            return
        if self.v41_mode and self.story.return_to is not None and p.x > BOSS_X:
            self.story.return_to = None
            self.open_story_prompt('arena')
            return
        if not self.practice_mode and not lv.boss_active and p.x > BOSS_X:
            if self.v41_mode and self.story.return_to is None and not self.story.arena:
                self.open_story_prompt("arena")
            else:
                self._activate_boss()

    def update_world(self, dt, s):
        if self.victory: return
        p, lv = self.p, self.level
        solids = lv.solids()
        if self.timestop <= 0:
            if self.v41_mode and not self.practice_mode:
                self.patrols.update(self, dt, Enemy)
            if self.repair:
                self.repair.tick(self, dt, Enemy)
            for e in self.enemies:
                if e.hp > 0 and abs(e.x - p.x) < 1000 and self.zones.contains(self, e.x):
                    if self.repair and getattr(e, 'raider', False):
                        self.repair.advance(self, e, dt)
                    else:
                        old_boss_phase = e.phase if e.kind == 'boss' else None
                        e.update(dt, self)
                        if (e.kind == 'boss' and old_boss_phase != e.phase
                                and self.v41_mode and not self.practice_mode):
                            if e.phase == 2:
                                self.sound_caption, self.caption_time = 'Hoàng hậu · Pha hai', 2.4
                                self.story_pages.append(STORY_TEXT['pages']['queen'])
                                if not self.radio_lines:
                                    self._pop_next_radio()
                            self.save_current_checkpoint()
                    if self.victory: return
            if self.queen:
                self.queen.update(self, dt)
            for b in self.ebullets:
                b["x"] += b["vx"] * dt
                b["y"] += b["vy"] * dt
                b["life"] -= dt
                br = pygame.Rect(int(b["x"] - b["r"]), int(b["y"] - b["r"]), int(b["r"] * 2), int(b["r"] * 2))
                if br.colliderect(p.rect()):
                    b["life"] = 0
                    self.hurt_player(b["dmg"], b)
                elif any(br.colliderect(sd) for sd in solids):
                    b["life"] = 0
            for e in self.enemies:
                if e.kind != 'brute' and not getattr(e, 'raider', False) and e.hp > 0 and e.freeze <= 0 and e.rect().colliderect(p.rect()):
                    self.hurt_player({"boss": 16, "flyer": 7}.get(e.kind, 8))
        self.ebullets = [b for b in self.ebullets if b["life"] > 0 and -200 < b["x"] < LEVEL_W + 200]
        for b in self.pshots:
            dx, dy = b['vx'] * dt, (b['vy'] + .5 * b['grav'] * dt) * dt
            step = math.hypot(dx, dy)
            previous = (b['x'], b['y'])
            fraction = min(1, b['remaining'] / step) if step else 1
            b['x'] += dx * fraction
            b['y'] += dy * fraction
            b['vy'] += b['grav'] * dt
            b['remaining'] -= step * fraction
            b['life'] = b['life'] - dt if b['remaining'] > 1e-6 else 0
            if any(sd.clipline(previous, (b['x'], b['y'])) for sd in solids):
                b['life'] = 0
                continue
            br = pygame.Rect(int(b["x"] - b["r"]), int(b["y"] - b["r"]), int(b["r"] * 2), int(b["r"] * 2))
            for e in self.enemies:
                if e.hp > 0 and id(e) not in b["hit"] and (br.colliderect(e.rect()) or e.rect().inflate(2*b['r'], 2*b['r']).clipline(previous, (b['x'], b['y']))) and self.visible(e):
                    b["hit"].add(id(e))
                    self.damage_enemy(e, b["dmg"], heavy=b["heavy"], burn=b["burn"], freeze=b["freeze"], chain=b["chain"], knock=10, source_form=b.get('form'))
                    if not b["pierce"]:
                        b["life"] = 0
                        break
            if not b["pierce"] and any(br.colliderect(sd) for sd in solids):
                b["life"] = 0
        self.pshots = [b for b in self.pshots if b["life"] > 0]
        for o in self.orbs:
            o[2] += 600 * dt
            o[1] = min(GROUND_Y - 10, o[1] + o[2] * dt)
            if abs(o[0] - p.x) < 40 and abs(o[1] - (p.y - 30)) < 60:
                o[2] = -9999
                if p.form == "human": p.energy = min(100, p.energy + 15)
                else: p.hp = min(100, p.hp + 5)
                self.burst(o[0], o[1], (120, 255, 150), 8, 120)
        self.orbs = [o for o in self.orbs if o[2] != -9999]
        self.enemies = [e for e in self.enemies if e.hp > 0]

    # ---------- VẼ ----------
    def txt(self, s, font, col, pos, center=False):
        img = font.render(s, True, col)
        self.screen.blit(img, img.get_rect(center=pos) if center else img.get_rect(topleft=pos))

    def draw(self, s):
        sc = self.screen
        sc.fill((8, 10, 24))
        if self.memory:
            self.memory.draw(self)
            return
        if self.mode == 'ending' and self.ending_scene:
            self.ending_scene.draw(sc, self.t, self.ui)
            return
        mouse_pos = pygame.mouse.get_pos() if pygame.display.get_init() else None
        if self.mode == "menu" or self.v41_screen == 'settings':
            if self.v41_mode:
                ui_state = self.build_v41_ui_state(s)
                scr = self.v41_screen if not self.story_prompt or self.story_prompt['key'] == 'intro' else 'story_prompt' 
                if self.show_journal:
                    scr = 'story_prompt'
                self.ui.draw_screen(sc, scr, ui_state, time_s=self.t, mouse_pos=mouse_pos, sprite_engine=self.sprites)
                return
            return self.draw_menu(s)
        shake = 0 if self.save_mgr.get_settings()['reduced_shake'] else self.shake
        ox = random.uniform(-shake, shake)
        oy = random.uniform(-shake, shake)
        cam = self.cam - ox
        self.draw_world(cam, oy)
        if self.v41_mode and not self.practice_mode and -40 < LAMP_X - cam < W + 40:
            self.draw_lamp(cam, oy)
        self.sprites.draw_fx(sc, cam, -oy)
        self.draw_fx_overlay(cam, oy)
        if self.extension:
            self.zones.draw(self, cam, oy)
        if self.v41_mode:
            if self.mode == 'play' and not self.story_prompt and not self.paused:
                self.draw_assists(cam, oy)
                if self.repair:
                    self.repair.draw(self, cam, oy)
                if self.relay:
                    self.relay.draw(self, cam, oy)
            ui_state = self.build_v41_ui_state(s)
            self.ui.draw_screen(sc, "practice" if self.practice_mode else "hud", ui_state, time_s=self.t, mouse_pos=mouse_pos, sprite_engine=self.sprites)
            if self.select_t > 0:
                self.ui.draw_screen(sc, "wheel", ui_state, time_s=self.t, mouse_pos=mouse_pos, sprite_engine=self.sprites)
            if self.story_prompt is not None or self.show_journal:
                self.ui.draw_screen(sc, "story_prompt", ui_state, time_s=self.t, mouse_pos=mouse_pos, sprite_engine=self.sprites)
            elif self.mode in ("win", "lose"):
                self.ui.draw_screen(sc, "result", ui_state, time_s=self.t, mouse_pos=mouse_pos, sprite_engine=self.sprites)
            elif self.paused and self.mode == "play":
                self.ui.draw_screen(sc, "pause", ui_state, time_s=self.t, mouse_pos=mouse_pos, sprite_engine=self.sprites)
        else:
            self.draw_hud(s)
            if self.mode in ("win", "lose"):
                self.draw_end()
            if self.paused and self.mode == "play":
                overlay = pygame.Surface((W, H), pygame.SRCALPHA)
                overlay.fill((4, 8, 24, 190))
                sc.blit(overlay, (0, 0))
                self.txt("TẠM DỪNG", self.f_l, (120, 255, 180), (W // 2, 190), True)
                self.txt("ESC / P: tiếp tục    R: chơi lại    M: về menu", self.f_m, (255, 255, 255), (W // 2, 255), True)
                self.txt("Đồ họa trạm không gian vũ trụ — hiệu ứng riêng từng nhân vật", self.f_s, (170, 210, 255), (W // 2, 295), True)

    def draw_world(self, cam, oy):
        sc, p = self.screen, self.p
        wstate = dict(
            crew_rescued=list(self.crew), checkpoint_idx=max(0, self.chapter),
            arena_locked=self.level.boss_active and not self.victory,
            jammer_active=not self.victory and self.jammer_cd <= 0 and self.t >= self.reveal_until,
            gate_open=self.level.gate_open,
            boss_active=False,  # The live boss sprite and HUD draw the telegraph.
            repairing_linh=bool(self.repair),
            fan=self.story.fan,
            scan=self.story.scan,
            power_choice=self.story.power,
            mask_t=self.mask_t,
            jammer_ready=(self.boss is not None and self.jammer_cd <= 0),
            player_x=p.x,
            inp_name=self.inp.name,
        )
        if self.practice_mode:
            self.world_renderer.draw_background(sc, cam, self.t)
            self.world_renderer.draw_solids(sc, cam)
        elif self.extension:
            self.extension.draw(self, cam, oy)
        else:
            self.world_renderer.draw_world(sc, cam, time_s=self.t, world_state=wstate, debug_collision=self.debug_collision)
        if not self.extension:
            self.zones.draw(self, cam, oy)
        if self.v41_mode and not self.practice_mode:
            self.patrols.draw(self, cam, oy)
        for ox_, oy_, _ in self.orbs:
            pygame.draw.circle(sc, (120, 255, 150), (int(ox_ - cam), int(oy_ + oy)), 8)
            pygame.draw.circle(sc, (255, 255, 255), (int(ox_ - cam), int(oy_ + oy)), 3)
        for de in self.dead_enemies:
            self.sprites.draw_actor(sc, de["uid"], de["x"] - cam, de["y"] + oy, height=de["h"], face=de["face"])
        if self.queen:
            self.queen.draw(self, cam, oy)
        for e in self.enemies:
            if self.zones.contains(self, e.x):
                self.draw_enemy(e, cam, oy)
        for fx_i, fx_x in enumerate(self.followers):     # phi hành đoàn đi theo
            fxp = p.x - p.face * (50 + fx_i * 34)
            xx = fxp - cam
            cid = f"crew_{fx_i}"
            self.sprites.ensure_actor(cid, "crew", "run" if p.moving else "idle", p.face)
            if self.repair and fx_x == Repair.x:
                offset = -39 if Repair.x <= p.x else 39
                self.sprites.draw_actor(sc, cid, Repair.x + offset - cam, GROUND_Y + oy, height=58, face=1)
            else:
                self.sprites.draw_actor(sc, cid, xx, p.y + oy, height=52, face=p.face)
        self.draw_player(cam, oy)
        for b in self.pshots:
            c = b["col"]
            pos = (int(b["x"] - cam), int(b["y"] + oy))
            if b["form"] == "wave":
                pygame.draw.ellipse(sc, (24, 34, 48), (pos[0] - 20, pos[1] - 15, 40, 30))
                pygame.draw.ellipse(sc, c, (pos[0] - 17, pos[1] - 12, 34, 24))
                pygame.draw.ellipse(sc, (255, 235, 190), (pos[0] - 7, pos[1] - 5, 14, 10))
            else:
                radius = max(2, int(b["r"]))
                pygame.draw.circle(sc, (24, 34, 48), pos, radius + 2)
                pygame.draw.circle(sc, c, pos, radius)
                pygame.draw.circle(sc, (245, 250, 255), (pos[0] - max(1, radius // 3), pos[1] - max(1, radius // 3)),
                                   max(1, radius // 3))
                if b["pierce"] or b["form"] == "feedback":
                    pygame.draw.line(sc, c, pos, (pos[0] - b["vx"] * .04, pos[1] - b["vy"] * .04), max(2, int(b["r"])))
        for b in self.ebullets:
            pos = (int(b["x"] - cam), int(b["y"] + oy))
            radius = max(3, int(b["r"]))
            pygame.draw.circle(sc, (34, 24, 42), pos, radius + 2)
            pygame.draw.circle(sc, b["col"], pos, radius)
            pygame.draw.circle(sc, (255, 225, 220), (pos[0] - 2, pos[1] - 2), max(1, radius // 3))
        for a, b_, c, d, l, col in self.arcs:
            pts = [(a - cam, b_ + oy)]
            for i in range(1, 6):
                pts.append((lerp(a, c, i / 6) - cam + random.uniform(-8, 8), lerp(b_, d, i / 6) + oy + random.uniform(-8, 8)))
            pts.append((c - cam, d + oy))
            pygame.draw.lines(sc, col, False, pts, 4)
        for q in self.parts:
            k = q["life"] / q["max"]
            pos = (int(q["x"] - cam), int(q["y"] + oy))
            sz = max(1, int(q["size"] * (k if q["shape"] != "star" else 1)))
            sh = q["shape"]
            if sh == "shard":
                pygame.draw.polygon(sc, q["col"], [(pos[0], pos[1] - sz * 2), (pos[0] + sz, pos[1] + sz), (pos[0] - sz, pos[1] + sz)])
            elif sh == "star":
                pygame.draw.line(sc, q["col"], (pos[0] - sz, pos[1]), (pos[0] + sz, pos[1]), 2)
                pygame.draw.line(sc, q["col"], (pos[0], pos[1] - sz), (pos[0], pos[1] + sz), 2)
            elif sh == "leaf":
                pygame.draw.ellipse(sc, q["col"], (pos[0] - sz, pos[1] - sz // 2, sz * 2, sz))
            else:
                pygame.draw.circle(sc, q["col"], pos, sz)
        if self.pulse_r:                                  # xung radar / nổ vũ trụ
            col = (80, 255, 160) if p.form == "human" else (255, 255, 255)
            pygame.draw.circle(sc, col, (int(p.x - cam), int(p.y - 40 + oy)), int(self.pulse_r * (220 if p.form == "human" else 80)), 3)

    def draw_enemy(self, e, cam, oy):
        sc = self.screen
        x, y = e.x - cam, e.y + oy
        if x < -150 or x > W + 150:
            return
        r = pygame.Rect(int(x - e.w / 2), int(y - e.h), e.w, e.h)
        k = e.kind
        alpha = 255
        if k == "stealth" and not self.visible(e):
            alpha = 42 if int(self.t * 8) % 3 == 0 else 18
        act = e.anim_state if e.anim_state in ("attack", "lunge", "summon", "hit") else ("move" if abs(e.dx) > 0.2 or k == "flyer" else "idle")
        self.sprites.ensure_actor(e.uid, k, act, e.face)
        self.sprites.draw_actor(sc, e.uid, x, y, height=e.h, face=e.face, alpha=alpha, flash=e.flash)
        windup = max(0.0, float(getattr(e, 'windup', 0.0)))
        if windup > 0 and k != "boss":
            total = max(.01, float(getattr(e, 'windup_total', windup)))
            progress = max(0.0, min(1.0, 1.0 - windup / total))
            cue = (255, 115, 88) if progress > .68 else (255, 190, 100)
            if k == "brute":
                strike = e.rect().move(getattr(e, 'attack_face', e.face) * 28, 0).inflate(36, 0)
                warning = pygame.Surface((max(1, strike.w), 14), pygame.SRCALPHA)
                warning.fill((*cue, int(55 + progress * 70)))
                sc.blit(warning, (strike.left - cam, strike.bottom - 17 + oy))
                pygame.draw.line(sc, cue, (strike.left - cam, strike.bottom - 17 + oy),
                                 (strike.right - cam, strike.bottom - 17 + oy), 2)
            else:
                start = (int(x), int(y - e.h * .56))
                target = (int(self.p.x - cam), int(self.p.y - self.p.size[1] * .55 + oy))
                # Broken aim line reads as a warning, not as a guaranteed hit.
                dx, dy = target[0] - start[0], target[1] - start[1]
                length = math.hypot(dx, dy)
                if length > 1:
                    ux, uy = dx / length, dy / length
                    end = min(length, 300)
                    for along in range(0, int(end), 18):
                        a = (int(start[0] + ux * along), int(start[1] + uy * along))
                        b = (int(start[0] + ux * min(end, along + 8)), int(start[1] + uy * min(end, along + 8)))
                        pygame.draw.line(sc, cue, a, b, 2)
        if k == "boss":
            if e.phase == 2 and self.t >= self.reveal_until:
                pygame.draw.ellipse(sc, (120, 200, 255), r.inflate(12, 12), 3)
            if e.telegraph > 0:
                tx = x + e.face * 220
                pygame.draw.line(sc, (255, 80, 90), (int(x), int(y - e.h * 0.4)), (int(tx), int(y - e.h * 0.4)), 4)
        if e.max > 1 and k != "boss":
            pygame.draw.rect(sc, (60, 20, 20), (r.left, r.top - 14, e.w, 4))
            pygame.draw.rect(sc, (90, 230, 110), (r.left, r.top - 14, e.w * max(0, e.hp) / e.max, 4))
        if e.freeze > 0:
            pygame.draw.rect(sc, (200, 235, 255), r.inflate(6, 6), 2, border_radius=8)

    def draw_player(self, cam, oy):
        p, tr = self.p, self.trans
        form, height = p.form, p.size[1]
        bright, scale = 0, 1.0
        if tr:
            pr = tr["t"] / tr["dur"]
            half = 0.4 if tr["out"] else 0.5
            if pr < half:                                  # trước khi đổi: người sáng dần, rung
                form, bright, scale = tr.get("source", "human" if not tr["out"] else p.form), int(255 * pr / half), 1 + .08 * math.sin(pr * 40)
                height = FORMS[form]["size"][1]
            else:                                          # sau khi đổi: dạng mới phình ra
                k = (pr - half) / (1 - half)
                form, bright, scale = tr["form"], int(255 * (1 - k)), max(.05, ease_back(min(1, k * 1.4)))
                height = FORMS[form]["size"][1]
        if self.v41_mode:
            q_h = max(16, int(round((height * scale) / 4.0) * 4))
            self.sprites.ensure_actor("player", form, "idle", p.face)
            alpha = 100 if (p.guard == "ghost" or (p.inv > 0 and int(self.t * 20) % 2)) else 255
            # Use the character's own sprite as the dash trail instead of
            # hard-edged geometric streaks. Tinted, fading afterimages retain
            # each alien's silhouette and blend naturally with the pixel art.
            if p.dash_t > 0:
                state = self.sprites.actors.get("player")
                if state:
                    trail_color = {
                        "human": (205, 225, 255), "swampfire": (255, 174, 105),
                        "humungousaur": (225, 195, 150), "bigchill": (170, 235, 255),
                        "feedback": (145, 245, 235), "waybig": (255, 218, 150),
                        "alienx": (225, 175, 255),
                    }.get(form, (205, 225, 255))
                    image, (ax, ay) = self.sprites.get_frame(
                        state.anim.key, state.anim.frame, q_h, p.face)
                    pivot_y = actor_pivot(form, p.y + oy, q_h, state.action)
                    fade = max(0.0, min(1.0, p.dash_t / .24))
                    for distance, strength in ((.34, 34), (.18, 62)):
                        echo = image.copy()
                        echo.fill((*trail_color, 255), special_flags=pygame.BLEND_RGBA_MULT)
                        echo.set_alpha(int(strength * fade))
                        echo_x = int(round(p.x - cam - ax - p.face * q_h * distance))
                        self.screen.blit(echo, (echo_x, int(round(pivot_y - ay))))
            self.sprites.draw_actor(self.screen, "player", p.x - cam, p.y + oy, height=q_h, face=p.face, alpha=alpha, flash=bright / 255.0)
        else:
            aim = (abs(p.aim[0]) if abs(p.aim[0]) > .1 else 0.0, p.aim[1])
            n = math.hypot(*aim) or 1
            action = "skill" if tr else (self.anim_action if self.anim_action_t > 0 else ("run" if p.moving else "idle"))
            index = self.action_frame() if not tr and self.anim_action_t > 0 else None
            anim_clock = p.anim if action == "run" else self.t
            if action == 'dash':
                action = 'attack'
            animated = make_animated_sprite(form, action, anim_clock, height * scale, p.face, index)
            if animated is None:
                sprite, feet = make_sprite(form, self.t, p.moving,
                                           (aim[0] / n if aim[0] or aim[1] else 1,
                                            aim[1] / n if aim[0] or aim[1] else 0),
                                           height * scale, p.face)
            else:
                sprite, feet = animated
            if bright:
                sprite.fill((bright, bright, bright, 0), special_flags=pygame.BLEND_RGB_ADD)
            if p.guard == "ghost" or (p.inv > 0 and int(self.t * 20) % 2):
                sprite.set_alpha(100)
            self.screen.blit(sprite, (p.x - cam - sprite.get_width() / 2, p.y + oy - feet))
        if p.guard in ("shield", "cosmic", "godguard") or (p.guard == "armor"):
            c = {"shield": (120, 255, 220), "cosmic": (255, 255, 255), "godguard": (255, 70, 90), "armor": (255, 180, 100)}[p.guard]
            rr = int(p.size[1] * .62)
            pygame.draw.circle(self.screen, c, (int(p.x - cam), int(p.y - p.size[1] * .5 + oy)), rr, 3)
        if p.rampage > 0:
            pygame.draw.circle(self.screen, (255, 160, 60), (int(p.x - cam), int(p.y - p.size[1] * .5 + oy)), int(p.size[1] * .7), 1)
    def draw_fx_overlay(self, cam, oy):
        if self.finisher and self.end_t > 1.25:
            x, y = self.finisher
            pos = (round(x - cam), round(y + oy))
            phase = (2.5 - self.end_t) / 1.25
            for i, col in enumerate(((92, 238, 220), (230, 126, 231), (255, 208, 125))):
                t = max(0, phase - .1 * i)
                radius = round(18 + 175 * (1 - (1 - t) ** 3))
                ring = pygame.Rect(0, 0, 2 * radius, 2 * radius)
                ring.center = pos
                for j in range(8):
                    a = j * math.pi / 4 + phase * (1 if i != 1 else -1)
                    pygame.draw.arc(self.screen, col, ring, a, a + .68 * (1-phase), max(1, round(4*(1-phase))))
        """Hoạt ảnh biến hình theo từng dạng + hiệu ứng toàn màn hình."""
        sc, p, tr = self.screen, self.p, self.trans
        cx, cy = int(p.x - cam), int(p.y - p.size[1] * .5 + oy)
        if self.timestop > 0:
            v = pygame.Surface((W, H), pygame.SRCALPHA)
            v.fill((60, 0, 20, 70))
            sc.blit(v, (0, 0))
            pygame.draw.circle(sc, (255, 70, 90), (cx, cy), int((4 - self.timestop) * 400) % 500, 2)
        if p.form == "bigchill" and not tr:
            pass
        if tr:
            form, t = tr["form"], tr["t"]
            pr = t / tr["dur"]
            S = pygame.Surface((W, H), pygame.SRCALPHA)
            if tr["out"]:
                pygame.draw.circle(S, (255, 70, 70, int(200 * (1 - pr))), (cx, cy), int(30 + pr * 260), 4)
            else:
                col = FORMS[form]["col"]
                if pr < .5:                                # biểu tượng Omnitrix (đồng hồ cát) + vòng xanh
                    r = int(20 + pr * 300)
                    pygame.draw.circle(S, (90, 255, 120, int(255 * (1 - pr * 1.6))), (cx, cy), r, 4)
                    s_ = 26 + 10 * math.sin(t * 30)
                    pygame.draw.polygon(S, (150, 255, 170, 230), [(cx - s_, cy - s_), (cx + s_, cy - s_), (cx, cy), ])
                    pygame.draw.polygon(S, (150, 255, 170, 230), [(cx - s_, cy + s_), (cx + s_, cy + s_), (cx, cy), ])
                if form == "swampfire":
                    for i in range(3):
                        pygame.draw.circle(S, (255, 140, 30, 150), (cx, cy), int(pr * (160 + i * 60)), 3)
                    pygame.draw.rect(S, (255, 120, 20, int(160 * math.sin(pr * 3.14))), (0, GROUND_Y - 6 + oy, W, 14))
                elif form == "humungousaur":
                    for i in range(3):
                        wv = max(0, pr * 700 - i * 150)
                        pygame.draw.ellipse(S, (170, 140, 100, int(170 * (1 - pr))), (cx - wv / 2, GROUND_Y - wv * .06 + oy, wv, wv * .12), 5)
                elif form == "bigchill":
                    for i in range(14):
                        a = i * 6.2832 / 14 + pr
                        r0, r1 = 30 + pr * 60, 80 + pr * 240
                        pygame.draw.line(S, (220, 245, 255, int(230 * (1 - pr))), (cx + math.cos(a) * r0, cy + math.sin(a) * r0),
                                         (cx + math.cos(a) * r1, cy + math.sin(a) * r1), 5)
                    for i in range(5):
                        pygame.draw.circle(S, (190, 225, 255, 40), (int(cx + math.sin(t * 3 + i) * 120), int(cy + math.cos(t * 2 + i * 2) * 80)), 70)
                elif form == "feedback":
                    if int(t * 24) % 2:
                        S.fill((255, 255, 120, 35))
                    elif int(t * 12) % 3 == 0:
                        S.fill((0, 0, 0, 60))
                elif form == "waybig":
                    for i in range(24):
                        a = i * 6.2832 / 24
                        r1 = 60 + pr * 700
                        pygame.draw.line(S, (255, 255, 255, int(220 * (1 - pr))), (cx, cy), (cx + math.cos(a) * r1, cy + math.sin(a) * r1), 3)
                    for i in range(2):
                        pygame.draw.circle(S, (200, 230, 255, int(200 * (1 - pr))), (cx, cy), int(pr * (300 + i * 200)), 6)
                elif form == "alienx":
                    S.fill((40, 0, 10, int(110 * math.sin(pr * 3.14))))
                    for i in range(90):
                        a, rr = i * .36 + t * 6, i * 6 * pr
                        pygame.draw.circle(S, (255, 60, 80, 200) if i % 3 else (255, 255, 255, 220), (int(cx + math.cos(a) * rr), int(cy + math.sin(a) * rr)), 3)
                    ang = t * 3
                    pts = [(cx + math.cos(ang + k * 1.0472) * 150 * pr, cy + math.sin(ang + k * 1.0472) * 150 * pr) for k in range(6)]
                    pygame.draw.polygon(S, (255, 60, 90, 230), pts, 3)
            sc.blit(S, (0, 0))
        if self.flash > 0 and not self.save_mgr.get_settings()['reduced_flash']:
            f = pygame.Surface((W, H), pygame.SRCALPHA)
            f.fill((*self.flash_col, int(220 * min(1, self.flash))))
            sc.blit(f, (0, 0))

    def draw_hud(self, s):
        return draw_hud(self, s)

    def draw_menu(self, s):
        sc = self.screen
        c = lambda t, f, col, y: self.txt(t, f, col, (W // 2, y), True)
        c("KẺ SĂN ALIEN", self.f_xl, (120, 255, 180), 55)
        c("Trạm không gian bỏ hoang – cứu phi hành đoàn, hạ Hoàng hậu Alien", self.f_m, (200, 210, 230), 105)
        L = [("TAY TRÁI", (255, 220, 120)), ("FIST: chạy trái | GUN: chạy phải", None), ("OPEN: đứng yên | V: nhảy", None),
             ("Đầy năng lượng: PINCH trái 0,5s rồi thả", None), ("1–5 ngón trái + PINCH phải 0,7s", None),
             ("Alien X: trong bảng, nắm hai tay 0,9s", None), ("Big Chill: nâng / hạ cổ tay trái", None)]
        R = [("TAY PHẢI", (255, 220, 120)), ("Ngón trỏ súng: bắn (8 hướng)", None), ("Nắm đấm: cận chiến", None),
             ("Tay mở (giữ): phòng thủ / bị động", None), ("Chữ V: chiêu đặc biệt", None), ("Tay mở vuốt ngang: lướt", None),
             ("Chụm ngón: cứu, lấy oxy 0,6s, mở cửa 1s", None)]
        if self.inp.name != "WEBCAM":
            L = [("BÀN PHÍM", (255, 220, 120)), ("A/D chạy, W/SPACE nhảy, S xuống", None), ("1-5 chọn dạng, 6 = Alien X", None),
                 ("O chai, B sách, K điện thoại", None)]
            R = [("CHUỘT", (255, 220, 120)), ("Chuột: ngắm, trái = bắn", None), ("F đấm, X phòng thủ", None),
                 ("R đặc biệt, Q lướt", None), ("E cứu người", None)]
        for i, (t, col) in enumerate(L): self.txt(t, self.f_m if col else self.f_s, col or (220, 225, 240), (90, 150 + i * 28))
        for i, (t, col) in enumerate(R): self.txt(t, self.f_m if col else self.f_s, col or (220, 225, 240), (500, 150 + i * 28))
        x = 50
        for i, f in enumerate(("human", "swampfire", "humungousaur", "bigchill", "feedback", "waybig", "alienx")):
            idle = make_animated_sprite(f, "idle", self.t + i, 64 if f != "waybig" else 72, 1)
            sp, _ = idle or make_sprite(f, self.t + i, False, (1, 0), 70, 1)
            sp = sp.subsurface(sp.get_bounding_rect())
            box = sp.get_rect().fit(pygame.Rect(0, 0, 118, 78 if f != "waybig" else 88))
            box.midbottom = (x + 40, 489)
            sc.blit(pygame.transform.smoothscale(sp, box.size), box)
            self.txt(FORMS[f]["vn"], self.f_s, FORMS[f]["col"], (x + 40, 506), True)
            x += 130
        c("ENTER hoặc hai tay cùng nắm đấm 1 giây để bắt đầu" if self.inp.name == "WEBCAM" else "Nhấn ENTER để bắt đầu", self.f_m, (255, 255, 255), 372)
        self.t += 1 / 60
        if self.hold_start:
            pygame.draw.rect(sc, (90, 230, 140), (W // 2 - 150, 395, int(300 * min(1, self.hold_start)), 8))
        if s.get("preview") is not None:
            preview = pygame.surfarray.make_surface(s["preview"].swapaxes(0, 1))
            sc.blit(pygame.transform.scale(preview, (144, 108)), (W - 154, 10))
        if s.get("warning"):
            c(s["warning"], self.f_s, (255,170,90), 132)
        if self.msg_t > 0:
            panel = pygame.Surface((W - 100, 38), pygame.SRCALPHA)
            panel.fill((45, 8, 18, 225))
            sc.blit(panel, (50, 310))
            pygame.draw.rect(sc, (255, 110, 120), (50, 310, W - 100, 38), 2, border_radius=8)
            self.txt(self.msg, self.f_s, (255, 235, 235), (W // 2, 329), True)

    def draw_end(self):
        v = pygame.Surface((W, H), pygame.SRCALPHA)
        v.fill((0, 0, 0, 170))
        self.screen.blit(v, (0, 0))
        win = self.mode == "win"
        self.txt("CHIẾN THẮNG! Trạm đã được giải phóng" if win else "THẤT BẠI! Ben đã ngã xuống", self.f_l,
                 (120, 255, 180) if win else (255, 110, 100), (W // 2, 200), True)
        self.txt(f"Điểm: {self.score}   Alien hạ: {self.kills}   Phi hành đoàn cứu được: {sum(self.crew)}/3", self.f_m, (255, 255, 255), (W // 2, 270), True)
        if win:
            crew_saved = sum(self.crew)
            epilogue = ("Toàn bộ phi hành đoàn đã được giải cứu." if crew_saved == len(CREW_X)
                        else f"Trạm đã an toàn, nhưng còn {len(CREW_X) - crew_saved} thành viên chưa được giải cứu.")
            self.txt(epilogue, self.f_m, (160, 220, 255), (W // 2, 310), True)
        self.txt("ENTER hoặc hai tay cùng nắm đấm 1 giây để chơi lại", self.f_m, (200, 210, 230), (W // 2, 360 if win else 330), True)


# =============================================================================
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hands", action="store_true", help="Mở webcam để chơi bằng một hoặc hai tay")
    ap.add_argument("--mouse", action="store_true")
    ap.add_argument("--yolo", action="store_true")
    ap.add_argument("--cam", type=int)
    a = ap.parse_args()
    pygame.init()
    try:
        screen = pygame.display.set_mode((W, H), pygame.DOUBLEBUF, vsync=1)
    except Exception:
        screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("Kẻ Săn Alien V4.1 – Tiếng Gõ Thứ Tư")
    game = Game(screen, MouseInput(), v41_mode=True)
    game.sprites.preload()
    game.world_renderer.preload()
    game.ui.preload_gameplay()
    preload_decks()
    game.audio.preload_all()
    clock, run = pygame.time.Clock(), True
    cfg = game.save_mgr.get_settings()
    game.camera_yolo = a.yolo or cfg['yolo_enabled']
    if a.cam is not None:
        game.camera_id = a.cam
    mode = cfg['control_mode']
    if a.mouse:
        mode = 'mouse'
    elif a.hands or a.cam is not None or a.yolo or mode == 'auto':
        mode = 'webcam'
    game.switch_controls(mode)
    try:
        while run and not game.quit_requested:
            dt = min(clock.tick(60) / 1000, 0.05)
            ev = pygame.event.get()
            for e in ev:
                if e.type == pygame.QUIT:
                    run = False
                elif e.type == pygame.KEYDOWN and e.key == pygame.K_c:
                    game.inp.recalibrate()
                else:
                    game.handle_v41_event(e)
            s = game.poll_controls(ev)
            game.update(dt, s)
            game.draw(s)
            pygame.display.flip()
    finally:
        game.cancel_camera_request()
        game.inp.close()
        pygame.quit()


if __name__ == "__main__":
    main()
