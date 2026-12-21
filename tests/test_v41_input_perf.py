"""Q3-01, Q3-02, Q3-03: V4.1 Input safety, 10-trial gesture benchmark CSV, and headless perf metrics."""
from __future__ import annotations

import csv
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

TESTS_DIR = Path(__file__).resolve().parent
ROOT = TESTS_DIR.parent
WORKSPACE = ROOT.parent
for p in (str(ROOT), str(TESTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import pygame
import ke_san_alien_contra as game
import v41_input as vi

METRICS_DIR = WORKSPACE / "QA" / "metrics"


def _cam_raw(
    captured_at: float,
    *,
    has_L: bool = True,
    has_R: bool = True,
    lg: str = "NONE",
    rg: str = "NONE",
    fingers: int = -1,
    wrist_l: tuple[float, float] | None = (0.3, 0.5),
    wrist_y: float | None = None,
    r_swipe: bool = False,
    camera_error: str = "",
    objects: tuple[str, ...] = (),
) -> dict:
    d = {
        "captured_at": captured_at,
        "has_L": has_L,
        "has_R": has_R,
        "lg": lg,
        "rg": rg,
        "fingers": fingers,
        "wrist_l": wrist_l,
        "r_swipe": r_swipe,
        "camera_error": camera_error,
        "objects": objects,
    }
    if wrist_y is not None:
        d["wrist_y"] = wrist_y
    return d


class V41InputSafetyTests(unittest.TestCase):
    """Q3-01: Webcam fallback, >0.3s stale release, two-hand gestures, transform wheel, Big Chill, interact, no-YOLO."""

    def test_camera_failure_and_stale_frame_release_all_holds(self):
        ctrl = vi.InputController()
        t = 10.0
        # Establish active held shoot + guard + move
        f1 = ctrl.update_webcam(_cam_raw(t, lg="GUN", rg="GUN"), now=t)
        self.assertFalse(f1.stale)
        self.assertEqual(f1.move_x, 1.0)
        self.assertTrue(f1.shoot_pressed)
        self.assertTrue(f1.shoot_held)

        # Stale frame (>0.30s) must release held actions and zero movement
        t_stale = t + 0.35
        f_stale = ctrl.update_webcam(_cam_raw(t, lg="GUN", rg="GUN"), now=t_stale)
        self.assertTrue(f_stale.stale)
        self.assertEqual(f_stale.move_x, 0.0)
        self.assertFalse(f_stale.shoot_held)
        self.assertTrue(f_stale.shoot_released)
        self.assertTrue(f_stale.status_msg)

        # Camera error fallback
        t2 = t_stale + 0.05
        f_err = ctrl.update_webcam(_cam_raw(t2, camera_error="Camera unavailable"), now=t2)
        self.assertTrue(f_err.stale)
        self.assertIn("Camera unavailable", f_err.status_msg)

        # Missing one hand releases holds
        t3 = t2 + 0.05
        ctrl.update_webcam(_cam_raw(t3, lg="NONE", rg="OPEN"), now=t3)
        t4 = t3 + 0.02
        f_miss = ctrl.update_webcam(_cam_raw(t4, has_R=False, rg="OPEN"), now=t4)
        self.assertTrue(f_miss.stale)
        self.assertTrue(f_miss.guard_released)
        self.assertFalse(f_miss.guard_held)

    def test_synthetic_two_hand_gestures_and_no_accidental_transform(self):
        ctrl = vi.InputController()
        t = 1.0
        # Move left (FIST), melee (FIST)
        f_l = ctrl.update_webcam(_cam_raw(t, lg="FIST", rg="FIST"), now=t, omnitrix_ready=True)
        self.assertEqual(f_l.move_x, -1.0)
        self.assertTrue(f_l.melee_pressed)
        self.assertFalse(f_l.wheel_open)

        # Move right (GUN), special (V), dash (r_swipe)
        t += 0.02
        f_r = ctrl.update_webcam(_cam_raw(t, lg="GUN", rg="V", r_swipe=True), now=t, omnitrix_ready=True)
        self.assertEqual(f_r.move_x, 1.0)
        self.assertTrue(f_r.special_pressed)
        self.assertTrue(f_r.dash_pressed)
        self.assertFalse(f_r.wheel_open)

        # Moving left wrist rapidly while pinching must NOT arm transform wheel
        for i in range(50):
            t += 0.02
            wx = 0.20 if (i % 2 == 0) else 0.45  # delta = 0.25 > left_move_threshold (0.08)
            fm = ctrl.update_webcam(
                _cam_raw(t, lg="PINCH", rg="PINCH", wrist_l=(wx, 0.5)),
                now=t,
                omnitrix_ready=True,
            )
            self.assertFalse(fm.wheel_open)
            self.assertEqual(ctrl.wheel_arm_t, 0.0)

    def test_transform_wheel_07s_pinch_arm_release_and_finger_selection(self):
        ctrl = vi.InputController()
        t = 5.0
        # Hold steady two-hand pinch for 0.70s -> opens wheel in wait_release state
        frame_out = None
        for _ in range(38):  # 37 * 0.02 = 0.74s
            frame_out = ctrl.update_webcam(
                _cam_raw(t, lg="PINCH", rg="PINCH", wrist_l=(0.3, 0.5)),
                now=t,
                omnitrix_ready=True,
            )
            t += 0.02
        self.assertTrue(frame_out.wheel_open)
        self.assertTrue(frame_out.wheel_wait_release)
        self.assertAlmostEqual(frame_out.wheel_world_scale, vi.WHEEL_WORLD_SCALE)

        # While still holding pinch (not released), finger selection must NOT trigger!
        for _ in range(30):
            frame_out = ctrl.update_webcam(
                _cam_raw(t, lg="PINCH", rg="PINCH", fingers=3, wrist_l=(0.3, 0.5)),
                now=t,
                omnitrix_ready=True,
            )
            t += 0.02
        self.assertIsNone(frame_out.selected_form)
        self.assertTrue(frame_out.wheel_wait_release)

        # Release both pinches -> clears wait_release
        frame_out = ctrl.update_webcam(
            _cam_raw(t, lg="OPEN", rg="NONE", fingers=3, wrist_l=(0.3, 0.5)),
            now=t,
            omnitrix_ready=True,
        )
        t += 0.02
        self.assertTrue(frame_out.wheel_open)
        self.assertFalse(frame_out.wheel_wait_release)

        # Hold 3 fingers + right PINCH for 0.45s -> selects bigchill
        selected = None
        for _ in range(26):  # 0.52s
            frame_out = ctrl.update_webcam(
                _cam_raw(t, lg="NONE", rg="PINCH", fingers=3, wrist_l=(0.3, 0.5)),
                now=t,
                omnitrix_ready=True,
            )
            t += 0.02
            if frame_out.selected_form is not None:
                selected = frame_out.selected_form
                break
        self.assertEqual(selected, "bigchill")
        self.assertFalse(ctrl.wheel_open)

    def test_bigchill_wrist_flight_deadzone_and_calibration(self):
        cal = vi.GestureCalibrator()
        for y in (0.48, 0.50, 0.52, 0.49, 0.51):
            cal.add_sample(y)
        prof = cal.finalize()
        self.assertAlmostEqual(prof.wrist_center_y, 0.50, places=2)

        ctrl = vi.InputController(calibration=prof)
        # Inside deadzone -> 0.0
        f_mid = ctrl.update_webcam(_cam_raw(1.0, wrist_y=0.50), now=1.0, is_bigchill=True)
        self.assertEqual(f_mid.move_y, 0.0)
        # Raised wrist (y < center - dz) -> negative move_y (fly up)
        f_up = ctrl.update_webcam(_cam_raw(1.02, wrist_y=0.25), now=1.02, is_bigchill=True)
        self.assertLess(f_up.move_y, -0.5)
        # Lowered wrist (y > center + dz) -> positive move_y (descend)
        f_dn = ctrl.update_webcam(_cam_raw(1.04, wrist_y=0.75), now=1.04, is_bigchill=True)
        self.assertGreater(f_dn.move_y, 0.5)

    def test_interact_1s_priority_arbitration_and_no_yolo_route(self):
        ctrl = vi.InputController(yolo_enabled=False)
        t = 2.0
        # Multiple nearby targets: rescue_pod must win over gate & oxygen_station
        triggered = None
        for _ in range(55):  # 54 * 0.02 = 1.08s
            f = ctrl.update_webcam(
                _cam_raw(t, lg="NONE", rg="PINCH", objects=("bottle", "book", "cell phone")),
                now=t,
                nearby_targets=("oxygen_station", "gate", "rescue_pod"),
            )
            t += 0.02
            # No-YOLO mode must strip YOLO objects completely
            self.assertEqual(f.yolo_objects, set())
            if f.interact_triggered is not None:
                triggered = f.interact_triggered
                break
        self.assertEqual(triggered, "rescue_pod")

        # Holding further without release must NOT re-trigger
        f_hold = ctrl.update_webcam(
            _cam_raw(t, lg="NONE", rg="PINCH"),
            now=t,
            nearby_targets=("rescue_pod",),
        )
        self.assertIsNone(f_hold.interact_triggered)


class V41BenchmarkAndPerfTests(unittest.TestCase):
    """Q3-02 & Q3-03: 10-trial gesture benchmark CSV and real headless FPS/p95/chapter stability."""

    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((game.W, game.H))

    def test_q302_10_trial_gesture_benchmark_csv(self):
        csv_path = METRICS_DIR / "gesture_benchmark.csv"
        res = vi.run_gesture_benchmark(csv_path)
        self.assertTrue(csv_path.exists())
        self.assertGreaterEqual(res["trials"], 10)
        self.assertGreaterEqual(res["accuracy"], 0.90)
        self.assertEqual(res["false_idle_rate"], 0.0)

        with csv_path.open("r", encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        self.assertGreaterEqual(len(rows), 10)
        self.assertEqual(set(rows[0].keys()), {"expected", "detected", "latency_ms", "false_idle"})

    def test_q303_headless_fps_p95_and_chapter_switch_stability(self):
        with tempfile.TemporaryDirectory() as td:
            save_path = Path(td) / "perf_save.json"
            g = game.Game(self.screen, game.MouseInput(), v41_mode=True, save_path=save_path)
            g.mode = "play"
            g.v41_screen = "hud"
            idle = g.inp.poll([])

            chapter_positions = [
                (0, 400.0),
                (1, 2600.0),
                (2, 4800.0),
            ]
            frame_times_ms: list[float] = []
            per_chapter: dict[str, dict] = {}

            for ch, px in chapter_positions:
                g.p.x = px
                g.p.y = float(game.GROUND_Y)
                g.p.hp = 100.0
                g.story_prompt = None
                g.paused = False
                ch_ms: list[float] = []
                # Warmup 3 frames
                for _ in range(3):
                    g.update(1 / 60, idle)
                    g.story_prompt = None
                    g.draw(idle)
                # Measure 60 frames per chapter
                for _ in range(60):
                    g.p.hp = 100.0
                    g.story_prompt = None
                    t0 = time.perf_counter()
                    g.update(1 / 60, idle)
                    g.draw(idle)
                    dt_ms = (time.perf_counter() - t0) * 1000.0
                    ch_ms.append(dt_ms)
                    frame_times_ms.append(dt_ms)
                ch_sorted = sorted(ch_ms)
                p95_ch = ch_sorted[int(0.95 * (len(ch_sorted) - 1))]
                mean_ch = sum(ch_ms) / len(ch_ms)
                per_chapter[f"chapter_{ch + 1}"] = {
                    "frames": len(ch_ms),
                    "mean_ms": round(mean_ch, 3),
                    "p95_ms": round(p95_ch, 3),
                    "fps": round(1000.0 / max(mean_ch, 1e-6), 2),
                }
                self.assertEqual(g.chapter, ch)

            all_sorted = sorted(frame_times_ms)
            mean_ms = sum(frame_times_ms) / len(frame_times_ms)
            p50_ms = all_sorted[len(all_sorted) // 2]
            p95_ms = all_sorted[int(0.95 * (len(all_sorted) - 1))]
            max_ms = all_sorted[-1]
            mean_fps = 1000.0 / max(mean_ms, 1e-6)

            METRICS_DIR.mkdir(parents=True, exist_ok=True)
            perf_path = METRICS_DIR / "perf_v41.json"
            payload = {
                "resolution": f"{game.W}x{game.H}",
                "total_frames": len(frame_times_ms),
                "mean_fps": round(mean_fps, 2),
                "mean_frame_ms": round(mean_ms, 3),
                "p50_frame_ms": round(p50_ms, 3),
                "p95_frame_ms": round(p95_ms, 3),
                "max_frame_ms": round(max_ms, 3),
                "chapters": per_chapter,
            }
            perf_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

            self.assertTrue(perf_path.exists())
            self.assertGreaterEqual(mean_fps, 30.0, f"Headless FPS too low: {mean_fps:.1f}")
            self.assertLessEqual(p95_ms, 33.34, f"p95 frame time exceeded 30 FPS budget: {p95_ms:.2f}ms")


if __name__ == "__main__":
    unittest.main()
