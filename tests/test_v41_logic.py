"""Q2-01 & Q2-02: Independent logic QA for story_v41.Story and alien_v4.Animation."""
from __future__ import annotations

import itertools
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
ALIEN_V4_CODE = ROOT / "assets" / "alien_v4" / "code"
if str(ALIEN_V4_CODE) not in sys.path:
    sys.path.insert(0, str(ALIEN_V4_CODE))

import alien_v4 as av4
import story_v41 as sv
import v41_combat as vc


def _play_route(
    crew_mask: tuple[bool, bool, bool],
    *,
    intro_mode: str = "reply",
    power_choice: int = 0,
    gate_choice: int = 0,
    signal_choice: int = 0,
) -> sv.Story:
    """Helper to run a complete campaign route through story_v41.Story."""
    st = sv.Story()
    if intro_mode == "skip":
        st.choose("intro", skip=True)
    elif intro_mode == "listen":
        st.choose("intro", 1)
    else:
        st.choose("intro", 0)

    # Pod 0: Linh
    st.choose("linh", 0 if crew_mask[0] else 1)
    # Power board
    st.choose("power", power_choice)
    # Pod 1: Minh
    st.choose("minh", 0 if crew_mask[1] else 1)
    # Gate
    st.choose("gate", gate_choice)
    # Pod 2: An
    st.choose("an", 0 if crew_mask[2] else 1)
    # Arena entry (index 0 when all 3 saved, index 1 when any missing)
    arena_enter_idx = 0 if all(crew_mask) else 1
    st.choose("arena", arena_enter_idx)
    # Victory signal
    st.choose("signal", signal_choice)
    return st


class StoryV41Tests(unittest.TestCase):
    """Q2-01: Story state machine, 8 rescue combinations, consequences, endings, schema validation."""

    def test_all_8_crew_combinations_and_3_endings(self):
        seen_branches: set[str] = set()
        for mask in itertools.product((False, True), repeat=3):
            with self.subTest(crew=mask):
                st = _play_route(mask, power_choice=0)
                self.assertEqual(st.crew, list(mask))
                expected_missing = [i for i, saved in enumerate(mask) if not saved]
                self.assertEqual(st.missing, expected_missing)
                self.assertTrue(st.arena)
                self.assertEqual(st.signal, "sent")

                count = sum(mask)
                ending_lines = st.ending()
                self.assertTrue(ending_lines)
                joined = "\n".join(ending_lines)

                if count == 3:
                    seen_branches.add("all")
                    self.assertIn("3/3", joined)
                    self.assertIn("Linh, Minh và An", joined)
                    self.assertEqual(st.replay_chapter, 0)
                elif count == 0:
                    seen_branches.add("alone")
                    self.assertIn("0/3", joined)
                    self.assertEqual(st.replay_chapter, 0)
                else:
                    seen_branches.add("some")
                    self.assertIn(f"{count}/3", joined)
                    for i, name in enumerate(sv.CREW):
                        if mask[i]:
                            self.assertIn(name, ending_lines[0])
                        else:
                            self.assertIn(f"0{i + 1} {name}", ending_lines[1])
                    expected_replay = 0 if not mask[0] else 1
                    self.assertEqual(st.replay_chapter, expected_replay)

        self.assertEqual(seen_branches, {"all", "some", "alone"})

    def test_intro_reply_listen_and_skip_propagate_to_clue(self):
        cases = [
            ("reply", dict(index=0, skip=False), "reply", "reply_clue", True),
            ("listen", dict(index=1, skip=False), "listen", "listen_clue", True),
            ("skip", dict(index=0, skip=True), "skip", "skip_clue", False),
        ]
        for label, kwargs, expected_opening, expected_clue_key, expects_pages in cases:
            with self.subTest(intro=label):
                st = sv.Story()
                res = st.choose("intro", **kwargs)
                self.assertTrue(res["changed"])
                self.assertEqual(st.opening, expected_opening)
                if expects_pages:
                    self.assertEqual(res["cue"], expected_opening)
                    self.assertEqual(len(res["pages"]), 2)
                    self.assertEqual(res["pages"][0], sv.TEXT["pages"][expected_opening])
                    self.assertEqual(res["pages"][1], sv.TEXT["pages"]["dock"])
                else:
                    self.assertEqual(res["cue"], "")
                    self.assertEqual(res["pages"], [])
                    self.assertIn(sv.TEXT["journal"]["intro_skip"], st.journal)

                # Second intro attempt must be ignored
                res2 = st.choose("intro", 0)
                self.assertFalse(res2["changed"])

                # Lab clue without Minh includes both opening clue and 'wave'
                pages = st.record_clue()
                self.assertTrue(st.clue)
                self.assertEqual(pages[0], sv.TEXT["pages"][expected_clue_key])
                self.assertEqual(pages[1], sv.TEXT["pages"]["wave"])
                # Once-only clue
                self.assertEqual(st.record_clue(), [])

    def test_power_choices_without_linh_and_skip_default_fan(self):
        # Fan only
        st_fan = sv.Story()
        res_fan = st_fan.choose("power", 0)
        self.assertTrue(res_fan["changed"])
        self.assertEqual(st_fan.power, "fan")
        self.assertTrue(st_fan.fan)
        self.assertFalse(st_fan.scan)
        self.assertEqual(res_fan["cue"], "fan")
        self.assertEqual(res_fan["pages"], [sv.TEXT["pages"]["fan"]])

        # Scan only
        st_scan = sv.Story()
        res_scan = st_scan.choose("power", 1)
        self.assertTrue(res_scan["changed"])
        self.assertEqual(st_scan.power, "scan")
        self.assertFalse(st_scan.fan)
        self.assertTrue(st_scan.scan)
        self.assertEqual(res_scan["cue"], "scan")
        self.assertEqual(res_scan["pages"], [sv.TEXT["pages"]["scan"]])

        # Skip defaults to fan with default_fan page
        st_skip = sv.Story()
        res_skip = st_skip.choose("power", skip=True)
        self.assertTrue(res_skip["changed"])
        self.assertEqual(st_skip.power, "fan")
        self.assertTrue(st_skip.fan)
        self.assertFalse(st_skip.scan)
        self.assertEqual(res_skip["pages"], [sv.TEXT["pages"]["default_fan"]])

        # Cannot re-choose power
        self.assertFalse(st_fan.choose("power", 1)["changed"])

    def test_linh_backup_activation_early_and_late_return(self):
        # Early rescue: Linh rescued before power board -> both fan & scan active for either choice
        for idx, power_name in ((0, "fan"), (1, "scan")):
            with self.subTest(timing="early", power=power_name):
                st = sv.Story()
                r_linh = st.choose("linh", 0)
                self.assertTrue(r_linh["changed"])
                self.assertEqual(r_linh["rescue"], 0)
                self.assertEqual(r_linh["cue"], "rescue")
                self.assertIn(sv.TEXT["labels"]["backup"], st.scene("power")["lines"])

                r_pow = st.choose("power", idx)
                self.assertTrue(r_pow["changed"])
                self.assertEqual(st.power, power_name)
                self.assertTrue(st.fan)
                self.assertTrue(st.scan)
                self.assertIn(sv.TEXT["pages"]["both"], r_pow["pages"])

        # Late return: Linh deferred -> power chosen (single system) -> arena return warp -> rescue Linh
        for idx, power_name in ((0, "fan"), (1, "scan")):
            with self.subTest(timing="late_return", power=power_name):
                st = sv.Story()
                self.assertTrue(st.choose("linh", 1)["changed"])
                self.assertFalse(st.crew[0])
                self.assertIn(sv.TEXT["labels"]["single"], st.scene("power")["lines"])

                self.assertTrue(st.choose("power", idx)["changed"])
                self.assertEqual(st.fan, power_name == "fan")
                self.assertEqual(st.scan, power_name == "scan")

                # Rescue Minh & An so Linh (index 0) is the only missing crew member
                self.assertTrue(st.choose("minh", 0)["changed"])
                self.assertTrue(st.choose("gate", 1)["changed"])
                self.assertTrue(st.choose("an", 0)["changed"])
                self.assertEqual(st.missing, [0])

                # Arena option 0 warps to Linh (index 0 - falsy int must not be lost!)
                r_warp = st.choose("arena", 0)
                self.assertTrue(r_warp["changed"])
                self.assertEqual(r_warp["warp"], 0)
                self.assertEqual(st.return_to, 0)
                self.assertFalse(st.arena)
                self.assertNotIn("arena", st.seen)

                # While return_to is active, arena cannot be re-entered
                self.assertFalse(st.choose("arena", 1)["changed"])

                # Rescue Linh on return -> clears return_to, activates BOTH systems, shows 'both'
                r_linh = st.choose("linh", 0)
                self.assertTrue(r_linh["changed"])
                self.assertEqual(r_linh["rescue"], 0)
                self.assertIsNone(st.return_to)
                self.assertTrue(st.crew[0])
                self.assertTrue(st.fan)
                self.assertTrue(st.scan)
                self.assertIn(sv.TEXT["pages"]["both"], r_linh["pages"])

                # Now all 3 crew are rescued: arena has only 1 choice ('Vào tổ')
                arena_scene = st.scene("arena")
                self.assertEqual(len(arena_scene["choices"]), 1)
                r_enter = st.choose("arena", 0)
                self.assertTrue(r_enter["changed"])
                self.assertTrue(st.arena)
                self.assertIsNone(r_enter["warp"])
                self.assertEqual(r_enter["cue"], "transmitter")

    def test_minh_emergency_heal_threshold_and_once_only(self):
        # Without Minh: never heals
        st_no_minh = sv.Story()
        st_no_minh.choose("arena", 1)
        self.assertEqual(st_no_minh.heal(20), 0)
        self.assertFalse(st_no_minh.heal_used)

        # With Minh: does not heal before arena
        st = sv.Story()
        st.choose("minh", 0)
        self.assertEqual(st.heal(sv.HEAL_THRESHOLD), 0)
        self.assertFalse(st.heal_used)

        # Enter arena
        st.choose("arena", 1)
        self.assertTrue(st.arena)

        # Above threshold or dead (<= 0): does not heal
        self.assertEqual(st.heal(sv.HEAL_THRESHOLD + 1), 0)
        self.assertEqual(st.heal(0), 0)
        self.assertEqual(st.heal(-5), 0)
        self.assertFalse(st.heal_used)

        # At exact threshold (30): heals once for 35
        self.assertEqual(st.heal(sv.HEAL_THRESHOLD), sv.HEAL_AMOUNT)
        self.assertTrue(st.heal_used)
        self.assertIn(sv.TEXT["journal"]["heal"], st.journal)

        # Second call: once-only -> returns 0
        self.assertEqual(st.heal(10), 0)

        # After victory signal: cannot heal even if unused
        st_won = sv.Story()
        st_won.choose("minh", 0)
        st_won.choose("arena", 1)
        st_won.choose("signal", 0)
        self.assertEqual(st_won.heal(10), 0)
        self.assertFalse(st_won.heal_used)

    def test_an_summon_block_once_only(self):
        # Without An: cannot block
        st_no_an = sv.Story()
        st_no_an.choose("arena", 1)
        self.assertFalse(st_no_an.block_summon())
        self.assertFalse(st_no_an.block_used)

        # With An: does not block before arena
        st = sv.Story()
        st.choose("an", 0)
        self.assertFalse(st.block_summon())
        self.assertFalse(st.block_used)

        # In arena: blocks once
        st.choose("arena", 1)
        self.assertTrue(st.block_summon())
        self.assertTrue(st.block_used)
        self.assertIn(sv.TEXT["journal"]["blocked"], st.journal)

        # Second call: once-only -> False
        self.assertFalse(st.block_summon())

        # After victory signal: cannot block even if unused
        st_won = sv.Story()
        st_won.choose("an", 0)
        st_won.choose("arena", 1)
        st_won.choose("signal", 0)
        self.assertFalse(st_won.block_summon())
        self.assertFalse(st_won.block_used)

    def test_gate_check_log_vs_open_direct(self):
        # Check log (index 0) -> ambush=True, gate_open=True, records clue, 'checked' page
        st_check = sv.Story()
        st_check.choose("linh", 0)
        self.assertIn(sv.TEXT["labels"]["near"], st_check.scene("gate")["lines"])
        res_check = st_check.choose("gate", 0)
        self.assertTrue(res_check["changed"])
        self.assertTrue(st_check.gate_open)
        self.assertTrue(st_check.ambush)
        self.assertTrue(st_check.clue)
        self.assertEqual(res_check["cue"], "gate")
        self.assertIn(sv.TEXT["pages"]["checked"], res_check["pages"])
        self.assertFalse(st_check.choose("gate", 1)["changed"])

        # Open direct (index 1) -> ambush=False, gate_open=True, records clue, 'direct' page
        st_direct = sv.Story()
        self.assertIn(sv.TEXT["labels"]["far"], st_direct.scene("gate")["lines"])
        res_direct = st_direct.choose("gate", 1)
        self.assertTrue(res_direct["changed"])
        self.assertTrue(st_direct.gate_open)
        self.assertFalse(st_direct.ambush)
        self.assertTrue(st_direct.clue)
        self.assertEqual(res_direct["cue"], "gate")
        self.assertIn(sv.TEXT["pages"]["direct"], res_direct["pages"])
        self.assertFalse(st_direct.choose("gate", 0)["changed"])

    def test_arena_return_warp_order_and_redefer(self):
        st = sv.Story()
        # Defer Linh and An, rescue Minh -> missing is [0, 2]
        st.choose("linh", 1)
        st.choose("minh", 0)
        st.choose("an", 1)
        self.assertEqual(st.missing, [0, 2])

        # Warp targets highest missing index first (An = 2)
        r1 = st.choose("arena", 0)
        self.assertTrue(r1["changed"])
        self.assertEqual(r1["warp"], 2)
        self.assertEqual(st.return_to, 2)
        self.assertIn("An", st.mission(4500))

        # Player can defer again on return, clearing return_to
        r_defer = st.choose("an", 1)
        self.assertTrue(r_defer["changed"])
        self.assertIsNone(st.return_to)
        self.assertFalse(st.crew[2])

        # Deferring a second time without return_to is ignored
        self.assertFalse(st.choose("an", 1)["changed"])

        # Signal skip vs explicit choices
        st.choose("arena", 1)
        self.assertFalse(st.choose("an", 0)["changed"])  # locked after entering arena
        r_sig = st.choose("signal", skip=True)
        self.assertTrue(r_sig["changed"])
        self.assertEqual(st.signal, "skip")
        self.assertEqual(r_sig["cue"], "ending")
        self.assertFalse(st.choose("signal", 0)["changed"])

    def test_invalid_choose_inputs_and_skip_restrictions(self):
        st = sv.Story()
        # Non-skippable scenes ignore skip=True
        for key in ("linh", "minh", "an", "gate", "arena"):
            with self.subTest(non_skippable=key):
                self.assertFalse(st.choose(key, skip=True)["changed"])

        # Out-of-range or bool index raises ValueError
        for bad_idx in (-1, 2, True, False, "0"):
            with self.subTest(bad_idx=bad_idx):
                with self.assertRaises(ValueError):
                    st.choose("intro", bad_idx)

    def test_failure_hints_and_fallback(self):
        for cause in ("gas", "fall", "lunge", "boss", "bullet", "contact"):
            self.assertEqual(sv.Story.failure(cause), sv.TEXT["failures"][cause])
        self.assertEqual(sv.Story.failure("unknown_cause"), sv.TEXT["failures"]["contact"])

    def test_from_dict_roundtrip_and_corrupt_state_rejection(self):
        st = _play_route((True, True, False), intro_mode="listen", power_choice=1, gate_choice=0, signal_choice=1)
        snap = st.snapshot()
        restored = sv.Story.from_dict(snap)
        self.assertEqual(restored.snapshot(), snap)

        # Mutating original lists does not mutate restored object
        snap["crew"][2] = True
        snap["seen"].append("extra")
        snap["journal"].append("mutated")
        self.assertFalse(restored.crew[2])
        self.assertNotIn("extra", restored.seen)
        self.assertNotIn("mutated", restored.journal)

        base = sv.Story().snapshot()
        corrupt_cases = [
            ("not_a_dict_none", None),
            ("not_a_dict_list", []),
            ("missing_key", {k: v for k, v in base.items() if k != "power"}),
            ("extra_key", {**base, "cheat": True}),
            ("bad_opening", {**base, "opening": "hack"}),
            ("bad_power", {**base, "power": "laser"}),
            ("bad_signal", {**base, "signal": "loud"}),
            ("crew_wrong_len", {**base, "crew": [True, False]}),
            ("crew_non_bool", {**base, "crew": [1, 0, 0]}),
            ("seen_unknown_scene", {**base, "seen": ["boss_room"]}),
            ("seen_duplicate", {**base, "seen": ["intro", "intro"]}),
            ("journal_too_long", {**base, "journal": ["x"] * 129}),
            ("journal_entry_too_long", {**base, "journal": ["x" * 257]}),
            ("journal_non_str", {**base, "journal": [123]}),
            ("flag_int_not_bool", {**base, "clue": 1}),
            ("ambush_without_gate", {**base, "ambush": True, "gate_open": False}),
            ("heal_used_without_arena", {**base, "crew": [False, True, False], "heal_used": True, "arena": False}),
            ("heal_used_without_minh", {**base, "crew": [False, False, False], "heal_used": True, "arena": True}),
            ("block_used_without_arena", {**base, "crew": [False, False, True], "block_used": True, "arena": False}),
            ("block_used_without_an", {**base, "crew": [False, False, False], "block_used": True, "arena": True}),
            ("return_to_bool", {**base, "return_to": True}),
            ("return_to_rescued_crew", {**base, "crew": [True, False, False], "return_to": 0}),
            ("return_to_out_of_range", {**base, "return_to": 5}),
            ("return_to_while_in_arena", {**base, "arena": True, "return_to": 0}),
        ]
        for name, payload in corrupt_cases:
            with self.subTest(corrupt=name):
                with self.assertRaises(ValueError):
                    sv.Story.from_dict(payload)


class AlienV4AnimationTests(unittest.TestCase):
    """Q2-02: Animation event_frame single emission, dt-jump, cancel, stride clock, 30 vs 60 FPS."""

    def test_single_event_emission_at_event_frame_all_event_clips(self):
        event_clips = [k for k, spec in av4.CLIPS.items() if spec["event_frame"] is not None]
        self.assertGreaterEqual(len(event_clips), 35)

        for key in event_clips:
            spec = av4.CLIPS[key]
            with self.subTest(clip=key):
                anim = av4.Animation(key)
                at = spec["event_frame"]
                event_time = anim.duration * at / spec["frames"]
                dt = 1.0 / 240.0
                events = []
                fired_at_frame = None
                fired_at_time = None

                steps = int(math.ceil(anim.duration / dt)) + 5
                for _ in range(steps):
                    ev = anim.advance(dt)
                    if ev is not None:
                        events.append(ev)
                        fired_at_frame = anim.frame
                        fired_at_time = anim.time
                    else:
                        if not anim.fired and at > 0:
                            self.assertLess(anim.time + 1e-9, event_time)

                self.assertEqual(events, [spec["event"]])
                self.assertTrue(anim.fired)
                self.assertIsNotNone(fired_at_frame)
                self.assertGreaterEqual(fired_at_frame, at)
                self.assertGreaterEqual(fired_at_time + 1e-9, event_time)
                # Further advances after done never emit again
                self.assertIsNone(anim.advance(1.0 / 60.0))

    def test_dt_jump_across_event_frame_fires_once(self):
        for key in ("human/shoot", "swampfire/melee", "waybig/special", "boss/lunge", "human/dash", "human/guard"):
            spec = av4.CLIPS[key]
            with self.subTest(clip=key):
                anim = av4.Animation(key)
                # Single huge dt jumping past both event_frame and full duration
                ev = anim.advance(anim.duration * 2.5)
                self.assertEqual(ev, spec["event"])
                self.assertTrue(anim.fired)
                self.assertTrue(anim.done)
                # Subsequent advances return None
                self.assertIsNone(anim.advance(0.1))

                # Negative dt does nothing and does not fire
                anim2 = av4.Animation(key)
                self.assertIsNone(anim2.advance(-0.5))
                self.assertEqual(anim2.time, 0.0)
                self.assertFalse(anim2.fired)

    def test_cancel_prevents_event_firing_and_start_resets(self):
        for key in ("human/shoot", "humungousaur/melee", "boss/summon", "human/guard"):
            spec = av4.CLIPS[key]
            with self.subTest(clip=key):
                anim = av4.Animation(key)
                anim.cancel()
                self.assertTrue(anim.done)
                self.assertFalse(anim.fired)
                self.assertIsNone(anim.advance(anim.duration))
                self.assertFalse(anim.fired)

                # Restarting clears cancelled/fired state
                anim.start(key)
                self.assertFalse(anim.cancelled)
                self.assertFalse(anim.fired)
                self.assertEqual(anim.advance(anim.duration), spec["event"])

        # Non-positive duration rejected
        anim = av4.Animation("human/idle")
        with self.assertRaises(ValueError):
            anim.start("human/shoot", duration=0.0)
        with self.assertRaises(ValueError):
            anim.start("human/shoot", duration=-0.2)

    def test_stride_driven_move_clock_zero_dx_does_not_advance(self):
        move_clips = [k for k in av4.CLIPS if k.endswith(("/move", "/run"))]
        self.assertGreaterEqual(len(move_clips), 10)

        for key in move_clips:
            with self.subTest(clip=key):
                anim = av4.Animation(key)
                # Stationary (dx=0) must NOT advance animation time or frame
                for _ in range(30):
                    self.assertIsNone(anim.advance(1.0 / 60.0, dx=0.0, stride=90.0))
                self.assertEqual(anim.time, 0.0)
                self.assertEqual(anim.frame, 0)

                # Positive dx advances proportionally to abs(dx)/stride
                anim.advance(1.0 / 60.0, dx=45.0, stride=90.0)
                self.assertAlmostEqual(anim.time, anim.duration * 0.5, places=9)

                # Negative dx (moving left) also advances by abs(dx)/stride
                anim.advance(1.0 / 60.0, dx=-45.0, stride=90.0)
                self.assertAlmostEqual(anim.time, anim.duration, places=9)
                self.assertEqual(anim.frame, 0)  # looped back to frame 0

                # Invalid stride raises ValueError
                with self.assertRaises(ValueError):
                    anim.advance(1.0 / 60.0, dx=10.0, stride=0.0)

        # Non-move clip ignores dx=0 and advances normally by dt
        shoot = av4.Animation("human/shoot")
        shoot.advance(0.1, dx=0.0, stride=90.0)
        self.assertAlmostEqual(shoot.time, 0.1, places=9)

    def test_30fps_vs_60fps_determinism(self):
        event_clips = [k for k, spec in av4.CLIPS.items() if spec["event_frame"] is not None]
        for key in event_clips:
            spec = av4.CLIPS[key]
            with self.subTest(event_clip=key):
                a30 = av4.Animation(key)
                a60 = av4.Animation(key)
                ev30, ev60 = [], []
                steps30 = int(math.ceil(a30.duration * 30)) + 2
                for _ in range(steps30):
                    e = a30.advance(1.0 / 30.0)
                    if e is not None:
                        ev30.append(e)
                    for _ in range(2):
                        e2 = a60.advance(1.0 / 60.0)
                        if e2 is not None:
                            ev60.append(e2)
                    # At every synchronized 1/30s boundary, fired state and frame match
                    self.assertEqual(a30.fired, a60.fired)
                    self.assertEqual(a30.frame, a60.frame)
                self.assertEqual(ev30, [spec["event"]])
                self.assertEqual(ev60, [spec["event"]])
                self.assertTrue(a30.done)
                self.assertTrue(a60.done)

        # Move clip determinism at 30 FPS vs 60 FPS for identical horizontal speed
        speed = 240.0  # px/s
        m30 = av4.Animation("human/move")
        m60 = av4.Animation("human/move")
        for _ in range(30):  # 1 second of travel
            m30.advance(1.0 / 30.0, dx=speed / 30.0, stride=90.0)
            m60.advance(1.0 / 60.0, dx=speed / 60.0, stride=90.0)
            m60.advance(1.0 / 60.0, dx=speed / 60.0, stride=90.0)
            self.assertAlmostEqual(m30.time, m60.time, places=9)
            self.assertEqual(m30.frame, m60.frame)


class CombatV41Tests(unittest.TestCase):
    """Q2-03: v41_combat.CombatEngine (35 skills, dash_kind, Way Big fire, 5 enemies, Boss, 30 vs 60 FPS)."""

    def test_all_7_forms_x_5_skills_35_skills_execute_at_event_frame(self):
        self.assertEqual(len(vc.FORMS), 7)
        self.assertEqual(len(vc.ACTIONS), 5)
        self.assertEqual(len(vc.SKILL_TABLE), 35)

        for form in vc.FORMS:
            for action in vc.ACTIONS:
                with self.subTest(form=form, action=action):
                    target = vc.EnemyActor("walker", 240.0)
                    target.hp = 50.0
                    eng = vc.CombatEngine(enemies=[target])
                    eng.player.x = 180.0
                    eng.player.face = 1
                    eng.player.set_form(form)
                    eng.player.charge = 100.0  # satisfy Feedback special/dash charge cost

                    accepted = eng.accept_action(action)
                    self.assertTrue(accepted, f"{form}/{action} should be accepted")

                    if action == "guard":
                        self.assertEqual(eng.player.guard, vc.GUARD_MODES[form])
                        eng.release_guard()
                        self.assertIsNone(eng.player.guard)
                    else:
                        self.assertIsNotNone(eng.player.pending)
                        self.assertFalse(eng.player.pending.executed)
                        # Step until animation finishes and verify skill_executed fires once
                        executed_events = []
                        for _ in range(60):
                            evs = eng.step(1.0 / 60.0)
                            executed_events.extend(e for e in evs if e["type"] == "skill_executed")
                        self.assertEqual(len(executed_events), 1)
                        self.assertEqual(executed_events[0]["form"], form)
                        self.assertEqual(executed_events[0]["action"], action)

    def test_distinct_dash_kinds_and_alienx_blink_wall_safety(self):
        expected = {
            "human": "evade",
            "swampfire": "wave",
            "humungousaur": "ram",
            "bigchill": "evade",
            "feedback": "zap",
            "waybig": "sweep",
            "alienx": "blink",
        }
        self.assertEqual(vc.DASH_KIND, expected)
        self.assertEqual(len(set(vc.DASH_KIND.values())), 6)  # 6 distinct mechanics across 7 forms

        # Alien X blink stops safely before a solid wall
        wall = vc.RectBox(350.0, 200.0, 40.0, 260.0)
        eng = vc.CombatEngine(solids=[wall])
        eng.player.x = 200.0
        eng.player.face = 1
        eng.player.set_form("alienx")
        self.assertTrue(eng.accept_action("dash"))
        for _ in range(30):
            eng.step(1.0 / 60.0)
        self.assertGreater(eng.player.x, 200.0)
        self.assertLessEqual(eng.player.rect().right, wall.left + 1e-6)

        # Swampfire dash spawns piercing burn wave projectile
        eng_sw = vc.CombatEngine()
        eng_sw.player.set_form("swampfire")
        self.assertTrue(eng_sw.accept_action("dash"))
        for _ in range(20):
            eng_sw.step(1.0 / 60.0)
        self.assertTrue(any(p.form == "wave" and p.burn for p in eng_sw.player_shots))

    def test_waybig_continuous_fire_never_resets_before_event_frame(self):
        eng = vc.CombatEngine()
        eng.player.set_form("waybig")
        executed = 0
        for _ in range(90):  # 1.5s continuous hold-to-fire
            evs = eng.step(1.0 / 60.0, shoot_held=True)
            executed += sum(1 for e in evs if e["type"] == "skill_executed" and e["action"] == "shoot")
        # Way Big shoot cd ~0.16s -> over 1.5s must fire multiple shots cleanly without stalling/resetting
        self.assertGreaterEqual(executed, 4)

        # Explicitly verify accept_action refuses to reset before event_frame fires
        eng2 = vc.CombatEngine()
        eng2.player.set_form("waybig")
        self.assertTrue(eng2.accept_action("shoot"))
        eng2.player.cd["shoot"] = 0.0  # force cd ready while clip has not reached event_frame
        self.assertFalse(eng2.accept_action("shoot"))

    def test_five_enemy_kinds_behaviors_and_stealth_visibility(self):
        kinds = ("walker", "flyer", "brute", "stealth", "boss")
        for k in kinds:
            e = vc.EnemyActor(k, 500.0)
            self.assertIn(f"{k}/idle", av4.CLIPS)
            self.assertTrue(e.alive)

        # Stealth enemy starts unrevealed (alpha=0.12) at distance > 170px, then reveals on human radar special
        stealth = vc.EnemyActor("stealth", 450.0)
        eng = vc.CombatEngine(enemies=[stealth])
        eng.player.x = 120.0
        self.assertFalse(eng.is_enemy_revealed(stealth))
        self.assertAlmostEqual(eng.enemy_alpha(stealth), 0.12)
        self.assertTrue(eng.accept_action("special"))  # human radar pulse
        for _ in range(30):
            eng.step(1.0 / 60.0)
        self.assertTrue(eng.is_enemy_revealed(stealth))
        self.assertAlmostEqual(eng.enemy_alpha(stealth), 1.0)

        # Brute melee slam damages player at contact event_frame
        brute = vc.EnemyActor("brute", 240.0)
        brute.cd = 0.0
        eng_b = vc.CombatEngine(enemies=[brute])
        eng_b.player.x = 180.0
        hp_before = eng_b.player.hp
        slammed = False
        for _ in range(60):
            evs = eng_b.step(1.0 / 60.0)
            if any(e["type"] == "brute_slam" for e in evs):
                slammed = True
                break
        self.assertTrue(slammed)
        self.assertLess(eng_b.player.hp, hp_before)

    def test_boss_two_phases_summon_block_jammer_and_death_damage_lock(self):
        st = sv.Story()
        st.choose("an", 0)
        st.choose("arena", 1)  # enter arena so An's block_summon is active

        boss = vc.EnemyActor("boss", 5000.0)
        eng = vc.CombatEngine(enemies=[boss], story=st)
        eng.player.x = vc.JAMMER_X  # 4720.0

        # Phase 1 -> Phase 2 at <= 50% HP
        self.assertEqual(boss.phase, 1)
        eng.damage_enemy(boss, boss.max_hp * 0.55, heavy=True)
        eng.step(1.0 / 60.0)
        self.assertEqual(boss.phase, 2)

        # Phase 2 armor reduces non-heavy unrevealed damage to 25%
        hp_p2 = boss.hp
        eng.damage_enemy(boss, 4.0, heavy=False)
        self.assertAlmostEqual(boss.hp, hp_p2 - 1.0)

        # Activate Jammer panel at x=4720 -> stuns boss & strips phase-2 armor
        self.assertTrue(eng.activate_jammer())
        self.assertGreater(boss.jammer_stun, 0.0)
        self.assertGreater(eng.jammer_cd, 0.0)
        self.assertFalse(eng.activate_jammer())  # on cooldown
        hp_jam = boss.hp
        eng.damage_enemy(boss, 4.0, heavy=False)
        self.assertAlmostEqual(boss.hp, hp_jam - 4.0)

        # Clear jammer stun and trigger boss summon -> An blocks FIRST summon, SECOND spawns walker
        boss.jammer_stun = 0.0
        boss.lunge_cd = 99.0
        boss.sumt = 0.0
        boss.cd = 99.0
        blocked_ev = False
        for _ in range(45):
            evs = eng.step(1.0 / 60.0)
            if any(e["type"] == "boss_summon_blocked" for e in evs):
                blocked_ev = True
                break
        self.assertTrue(blocked_ev)
        self.assertTrue(st.block_used)
        self.assertEqual(sum(1 for e in eng.enemies if e.kind == "walker" and e.alive), 0)

        boss.sumt = 0.0
        spawned_ev = False
        for _ in range(45):
            evs = eng.step(1.0 / 60.0)
            if any(e["type"] == "boss_summon_spawned" for e in evs):
                spawned_ev = True
                break
        self.assertTrue(spawned_ev)
        self.assertEqual(sum(1 for e in eng.enemies if e.kind == "walker" and e.alive), 1)

        # Seed an enemy bullet and kill boss -> victory lock clears bullets & blocks all player damage
        eng._spawn_enemy_bullet(boss)
        self.assertEqual(len(eng.enemy_bullets), 1)
        eng.damage_enemy(boss, 999.0, heavy=True)
        self.assertTrue(eng.victory)
        self.assertEqual(len(eng.enemy_bullets), 0)
        self.assertEqual(len(eng.player_shots), 0)
        self.assertEqual(sum(1 for e in eng.enemies if e.alive), 0)
        hp_after_win = eng.player.hp
        self.assertFalse(eng.hurt_player(50.0))
        self.assertEqual(eng.player.hp, hp_after_win)

    def test_combat_30fps_vs_60fps_determinism(self):
        def run_sim(fps: int) -> tuple[float, int, int]:
            dt = 1.0 / fps
            target = vc.EnemyActor("walker", 250.0)
            target.hp = 20.0
            eng = vc.CombatEngine(enemies=[target])
            eng.player.x = 180.0
            eng.player.set_form("swampfire")
            eng.accept_action("melee")
            executed = 0
            for _ in range(fps):  # 1.0 second
                evs = eng.step(dt)
                executed += sum(1 for e in evs if e["type"] == "skill_executed")
            return (round(target.hp, 4), executed, eng.kills)

        self.assertEqual(run_sim(30), run_sim(60))


if __name__ == "__main__":
    unittest.main()
