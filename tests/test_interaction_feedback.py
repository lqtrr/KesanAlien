import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from v41_ui import BASE_H, BASE_W, UIManager
from v41_world import WorldRenderer


class InteractionFeedbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((BASE_W, BASE_H))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_interaction_prompt_clamps_progress_and_stays_on_canvas(self):
        ui = UIManager()
        surface = pygame.Surface((BASE_W, BASE_H), pygame.SRCALPHA)
        box = ui.draw_interaction_prompt(
            surface,
            x=-100,
            y=999,
            label="Nối nguồn cho Linh",
            key="Chụm",
            progress=2.0,
            hold_s=1.0,
            kind="rescue",
            time_s=0.2,
        )
        self.assertGreaterEqual(box.left, 0)
        self.assertLessEqual(box.right, BASE_W)
        self.assertLessEqual(box.bottom, BASE_H + 8)

    def test_hud_renders_guard_and_boss_states_without_overlap_crash(self):
        ui = UIManager()
        surface = pygame.Surface((BASE_W, BASE_H), pygame.SRCALPHA)
        state = {
            "form": "humungousaur",
            "hp": 86,
            "energy": 74,
            "chapter_name": "CHƯƠNG 3: Hoàng hậu Alien",
            "crew_rescued": [True, True, True],
            "defending": True,
            "guard_left": 5.5,
            "guard_duration": 9,
            "guard_hp": 2,
            "guard_max_hp": 3,
            "guard_covered": True,
            "boss_hp": 42,
            "boss_max_hp": 80,
            "boss_phase": 2,
            "boss_telegraph": True,
            "mission_hint": "Bảo vệ Linh · Xòe tay phải",
            "interaction_prompt": {"x": 480, "y": 390, "label": "Gây nhiễu giáp", "kind": "jammer", "progress": 0.5},
            "cooldowns": {},
            "input_mode": "BÀN PHÍM",
            "head": (460, 320),
        }
        ui.draw_screen(surface, "hud", state, time_s=1.0)
        self.assertEqual(surface.get_size(), (BASE_W, BASE_H))
        self.assertGreater(surface.get_bounding_rect().w, 0)

    def test_world_props_render_rescue_and_boss_telegraphs(self):
        renderer = WorldRenderer()
        surface = pygame.Surface((BASE_W, BASE_H), pygame.SRCALPHA)
        renderer.draw_world(
            surface,
            0,
            time_s=1.25,
            world_state={
                "crew_rescued": [True, False, False],
                "checkpoint_idx": 1,
                "defending": True,
                "guard_x": 1050,
                "guard_radius": 104,
                "guard_covered": False,
                "guard_hp": 2,
                "guard_max_hp": 3,
                "guard_progress": 0.35,
                "guard_raiders": [820, 1260],
                "boss_active": True,
                "boss_x": 4620,
                "boss_hp": 48,
                "boss_max_hp": 80,
                "boss_phase": 2,
                "boss_telegraph": True,
                "boss_armor_open": False,
                "interaction_world_x": 1050,
                "interaction_kind": "rescue",
                "interaction_progress": 0.4,
            },
        )
        self.assertGreater(surface.get_bounding_rect().w, 0)


if __name__ == "__main__":
    unittest.main()
