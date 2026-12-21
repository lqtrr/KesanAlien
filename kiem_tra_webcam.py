"""Cong cu kiem tra webcam 2 tay + tuy chon YOLO cho Ke San Alien.

Chay: python kiem_tra_webcam.py [--cam 0] [--yolo]
Nhan ESC de thoat.
"""
import argparse
import os
import cv2
import mediapipe as mp
from ke_san_alien_contra import classify_static, count_fingers

LABELS = {
    "FIST": "NAM DAM", "GUN": "CHI NGON TRO", "OPEN": "XOE BAN TAY",
    "V": "CHU V", "PINCH": "CHUM NGON", "NONE": "CHUA RO"
}
OBJECT_LABELS = {
    "bottle": "CHAI - MAT NA OXY", "cup": "COC - MAT NA OXY",
    "book": "SACH - THE TU", "remote": "REMOTE - THE TU",
    "cell phone": "DIEN THOAI - CHIP ALIEN X"
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cam", type=int, default=0)
    ap.add_argument("--yolo", action="store_true")
    args = ap.parse_args()
    cap = cv2.VideoCapture(args.cam, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(args.cam)
    if not cap.isOpened():
        raise SystemExit(f"KHONG MO DUOC WEBCAM {args.cam}. Thu --cam 1 va kiem tra quyen Camera.")
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 960)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 540)
    hands = mp.solutions.hands.Hands(max_num_hands=2, model_complexity=0,
                                     min_detection_confidence=0.6, min_tracking_confidence=0.55)
    yolo = None
    if args.yolo:
        try:
            from ultralytics import YOLO
            yolo = YOLO("yolov8n.pt")
        except Exception as exc:
            print("YOLO khong san sang:", exc)
    frame_no = 0
    seen = {}
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("Webcam khong con tra frame.")
                break
            frame = cv2.flip(frame, 1)
            result = hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            detected = {"Left": "KHONG THAY", "Right": "KHONG THAY"}
            if result.multi_hand_landmarks:
                for landmarks, handed in zip(result.multi_hand_landmarks, result.multi_handedness):
                    side = handed.classification[0].label
                    pts = [(p.x, p.y) for p in landmarks.landmark]
                    gesture = classify_static(pts)
                    fingers = count_fingers(pts)
                    detected[side] = f"{LABELS.get(gesture, gesture)} | {fingers} ngon"
                    mp.solutions.drawing_utils.draw_landmarks(frame, landmarks, mp.solutions.hands.HAND_CONNECTIONS)
            if yolo and frame_no % 5 == 0:
                try:
                    pred = yolo(frame, verbose=False, conf=0.4, imgsz=320)[0]
                    for cls in pred.boxes.cls.tolist():
                        name = str(pred.names[int(cls)]).lower()
                        if name in OBJECT_LABELS:
                            seen[name] = frame_no
                except Exception as exc:
                    print("YOLO tam dung:", exc)
                    yolo = None
            cv2.rectangle(frame, (8, 8), (620, 105), (12, 20, 38), -1)
            cv2.putText(frame, "LEFT: " + detected["Left"], (20, 40), cv2.FONT_HERSHEY_SIMPLEX, .7, (100, 255, 170), 2)
            cv2.putText(frame, "RIGHT: " + detected["Right"], (20, 75), cv2.FONT_HERSHEY_SIMPLEX, .7, (120, 220, 255), 2)
            active = [OBJECT_LABELS[n] for n, stamp in seen.items() if frame_no - stamp < 20]
            if args.yolo:
                cv2.putText(frame, "YOLO: " + (", ".join(active) if active else "CHUA THAY VAT THE"),
                            (20, frame.shape[0] - 20), cv2.FONT_HERSHEY_SIMPLEX, .6, (255, 210, 120), 2)
            cv2.imshow("KE SAN ALIEN - KIEM TRA WEBCAM 2 TAY (ESC de thoat)", frame)
            frame_no += 1
            if cv2.waitKey(1) & 0xFF == 27:
                break
    finally:
        hands.close()
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
