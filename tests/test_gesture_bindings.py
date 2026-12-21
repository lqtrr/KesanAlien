"""Deterministic QA for the editable Gesture Kit 15 bindings."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import v41_input as vi

KIT_JSON = ROOT / 'assets' / 'gesture_kit' / 'synthetic.json'



def _raw(now: float, **changes):
    raw = {
        "captured_at": now,
        "has_L": True,
        "has_R": True,
        "lg": "NONE",
        "rg": "NONE",
        "fingers": -1,
        "wrist_l": (0.3, 0.5),
        "objects": (),
    }
    raw.update(changes)
    return raw


class GestureBindingTests(unittest.TestCase):
    def test_config_covers_all_fifteen_and_has_unique_keys(self):
        cfg = vi.load_gesture_bindings()
        self.assertEqual(cfg["schema"], "ke-san-alien.gesture-bindings.v1")
        contexts = cfg["contexts"]
        seen = set()
        for context, mapping in contexts.items():
            self.assertIsInstance(mapping, dict, context)
            self.assertEqual(len(mapping), len(set(mapping)), context)
            for key in mapping:
                seen.add(key.rsplit(":", 1)[-1])
        self.assertTrue(set(vi.GESTURE_IDS).issubset(seen))

    def test_kit_30_samples_match_expected_cards(self):
        samples = json.loads(KIT_JSON.read_text(encoding="utf-8"))
        expected_poses = {"open", "pinch", "gun", "thumb", "down_thumb", "hi",
                          "fist", "ok", "ell", "rock", "one"}
        self.assertEqual(len(samples), 30)
        for sample in samples:
            frames = [
                (frame["t"], [tuple(point) for point in frame["hands"][0]["points"]])
                for frame in sample["frames"]
            ]
            group = "pose" if sample["id"] in expected_poses else ("action" if sample["id"] in {"shoot", "snap"} else "object")
            with self.subTest(sample=sample["id"], side=sample["frames"][0]["hands"][0]["side"]):
                self.assertEqual(vi.recognize_gesture15_sequence(frames, group=group), sample["id"] if sample["id"] != "one" else "one")

    def test_stateful_recognizer_enforces_pose_hold_and_one_shot_actions(self):
        samples = json.loads(KIT_JSON.read_text(encoding="utf-8"))
        open_sample = next(s for s in samples if s["id"] == "open")
        open_lm = [tuple(point) for point in open_sample["frames"][0]["hands"][0]["points"]]
        pose = vi.GestureKit15Recognizer()
        self.assertIsNone(pose.update(open_lm, 0)["pose"])
        self.assertIsNone(pose.update(open_lm, 239)["pose"])
        self.assertEqual(pose.update(open_lm, 240)["pose"], "open")

        for wanted in ("shoot", "snap", "pick", "squeeze"):
            sample = next(s for s in samples if s["id"] == wanted)
            group = "action" if wanted in {"shoot", "snap"} else "object"
            reader = vi.GestureKit15Recognizer()
            emitted = []
            for frame in sample["frames"]:
                lm = [tuple(point) for point in frame["hands"][0]["points"]]
                out = reader.update(lm, frame["t"], group=group)
                if out["event"]:
                    emitted.append(out["event"])
            self.assertEqual(emitted, [wanted])

    def test_router_keeps_contexts_separate(self):
        router = vi.GestureBindingRouter()
        self.assertEqual(router.action_for("MENU", "ok"), "confirm")
        self.assertEqual(router.action_for("COMBAT", "gun", hand="right"), "shoot")
        self.assertEqual(router.action_for("INTERACTION", "open", hand="left"), "protect_linh")
        routed = router.route("INTERACTION", left="open", right="squeeze")
        self.assertEqual(routed["action"], "protect_linh")
        self.assertEqual(routed["hand"], "left")

    def test_input_controller_accepts_all_new_camera_fields(self):
        ctrl = vi.InputController()
        frame = ctrl.update_webcam(_raw(1.0, left_gesture="thumb", right_gesture="gun"), now=1.0)
        self.assertEqual(frame.move_x, 0.0)
        self.assertTrue(frame.jump_pressed)
        self.assertTrue(frame.shoot_pressed)
        self.assertEqual(frame.gesture_action, "shoot")
        self.assertEqual(frame.gesture_id, "gun")

        frame2 = ctrl.update_webcam(_raw(1.02, gesture_context="INTERACTION", left_gesture="open", right_gesture="squeeze"), now=1.02)
        self.assertTrue(frame2.guard_held)
        self.assertTrue(frame2.interact_held)
        self.assertEqual(frame2.gesture_context, "INTERACTION")

        frame3 = ctrl.update_webcam(_raw(1.04, action_gesture="snap"), now=1.04)
        self.assertTrue(frame3.dash_pressed)
        self.assertEqual(frame3.gesture_action, "dash")

        thumb_dash = vi.InputController().update_webcam(
            _raw(1.06, right_gesture="thumb"), now=1.06
        )
        self.assertTrue(thumb_dash.dash_pressed)
        self.assertEqual(thumb_dash.gesture_action, "dash")

    def test_menu_bindings_emit_navigation_confirm_and_back_edges(self):
        ctrl = vi.InputController()
        previous = ctrl.update_webcam(
            _raw(3.0, gesture_context="MENU", left_gesture="one"), now=3.0
        )
        self.assertEqual(previous.choice_dir, -1)
        self.assertFalse(previous.choice_confirm)

        # A held pose navigates once, and a neutral frame re-arms the edge.
        held = ctrl.update_webcam(
            _raw(3.02, gesture_context="MENU", left_gesture="one"), now=3.02
        )
        self.assertEqual(held.choice_dir, 0)
        ctrl.update_webcam(
            _raw(3.04, gesture_context="MENU", left_gesture="none"), now=3.04
        )
        following = ctrl.update_webcam(
            _raw(3.06, gesture_context="MENU", right_gesture="one"), now=3.06
        )
        self.assertEqual(following.choice_dir, 1)

        ctrl.update_webcam(
            _raw(3.08, gesture_context="MENU", right_gesture="none"), now=3.08
        )
        confirm = ctrl.update_webcam(
            _raw(3.10, gesture_context="MENU", right_gesture="ok"), now=3.10
        )
        self.assertTrue(confirm.choice_confirm)
        confirm_held = ctrl.update_webcam(
            _raw(3.12, gesture_context="MENU", right_gesture="ok"), now=3.12
        )
        self.assertFalse(confirm_held.choice_confirm)

        ctrl.update_webcam(
            _raw(3.14, gesture_context="MENU", right_gesture="none"), now=3.14
        )
        cancel = ctrl.update_webcam(
            _raw(3.16, gesture_context="MENU", right_gesture="down_thumb"), now=3.16
        )
        self.assertTrue(cancel.pause_pressed)
        self.assertEqual(cancel.gesture_action, "cancel")

    def test_editing_a_binding_changes_the_emitted_control(self):
        cfg = vi.load_gesture_bindings()
        cfg["contexts"]["COMBAT"]["right:gun"] = "special"
        ctrl = vi.InputController(gesture_bindings=cfg)
        frame = ctrl.update_webcam(
            _raw(5.0, right_gesture="gun", gesture_context="COMBAT"), now=5.0
        )
        self.assertTrue(frame.special_pressed)
        self.assertFalse(frame.shoot_pressed)
        self.assertEqual(frame.gesture_action, "special")

    def test_menu_keeps_legacy_labels_when_kit_ids_are_absent(self):
        ctrl = vi.InputController()
        previous = ctrl.update_webcam(
            _raw(6.0, gesture_context="MENU", lg="FIST", rg="NONE"), now=6.0
        )
        self.assertEqual(previous.choice_dir, -1)
        ctrl.update_webcam(
            _raw(6.02, gesture_context="MENU", lg="NONE", rg="NONE"), now=6.02
        )
        confirm = ctrl.update_webcam(
            _raw(6.04, gesture_context="MENU", lg="NONE", rg="PINCH"), now=6.04
        )
        self.assertTrue(confirm.choice_confirm)

    def test_story_prompt_ok_and_open_both_skip(self):
        ctrl = vi.InputController()
        f = ctrl.update_webcam(_raw(4.0, left_gesture="one", right_gesture="ok"), now=4.0, story_prompt=True)
        self.assertEqual(f.choice_dir, 1)
        self.assertTrue(f.choice_confirm)
        f_skip = ctrl.update_webcam(_raw(4.02, left_gesture="open", right_gesture="open"), now=4.02, story_prompt=True)
        self.assertTrue(f_skip.skip_held)

    def test_two_hand_l_opens_transform_wheel(self):
        ctrl = vi.InputController()
        out = None
        now = 8.0
        for _ in range(40):
            out = ctrl.update_webcam(_raw(now, left_gesture="ell", right_gesture="ell"), now=now, omnitrix_ready=True)
            now += 0.02
        self.assertIsNotNone(out)
        self.assertTrue(out.wheel_open)
        self.assertTrue(out.wheel_wait_release)
        self.assertIn("Chữ L", out.gesture_hint)


if __name__ == "__main__":
    unittest.main()
