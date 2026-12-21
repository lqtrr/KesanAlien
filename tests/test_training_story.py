"""Exercise the actual V4.1 training and story screens with Pygame events."""
import os
import sys
import tempfile
import unittest
from itertools import product
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pygame
import ke_san_alien_contra as game
from story_v41 import Story, TEXT


class TrainingStoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((game.W, game.H))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.save = Path(tmp.name) / "campaign.json"
        self.lobby()

    def lobby(self):
        self.g = game.Game(self.screen, game.MouseInput(), v41_mode=True, save_path=self.save)
        self.idle = self.g.inp.poll([])
        self.click("enter_lobby")
        self.assertEqual(self.g.v41_screen, "lobby")

    def click(self, name):
        self.g.draw(self.idle)
        buttons = {b.id: b for b in self.g.ui.buttons if b.enabled}
        self.assertIn(name, list(buttons))
        pos = buttons[name].rect.center
        self.assertEqual(self.g.ui.hit_test(pos).id, name)
        self.assertTrue(self.g.handle_v41_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=pos)))

    def press(self, key):
        self.g.draw(self.idle)
        self.g.handle_v41_event(pygame.event.Event(pygame.KEYDOWN, key=key))

    def tick(self, frames=1, **inputs):
        state = dict(self.idle, **inputs)
        for _ in range(frames):
            self.g.update(1 / 60, state)

    def settle(self, expected):
        self.tick()
        for _ in range(120):
            if not self.g.trans:
                break
            self.tick()
        self.assertIsNone(self.g.trans)
        self.assertEqual(self.g.p.form, expected)
        self.assertEqual(self.g.sprites.actors["player"].actor_kind, expected)
        self.assertTrue(self.g.practice_mode)
        self.assertEqual(self.g.mode, "play")

    def test_number_keys_switch_between_aliens_and_back_to_ben(self):
        self.click("practice")
        for num in (1, 2, 3, 4, 5, 6, 1, 0, 6, 0):
            self.press(pygame.K_0 + num)
            self.settle(game.FINGER_FORM.get(num, "human"))
            self.assertEqual(self.g.p.energy, 100)
        self.assertFalse(self.g.practice_tried)

    def test_all_35_skill_buttons_trigger_gameplay(self):
        self.click("practice")
        g = self.g
        tried = set()
        for form in (*game.FINGER_FORM.values(), "human"):
            self.click("practice_form_" + form)
            self.settle(form)
            for i, skill in enumerate(("shoot", "melee", "guard", "special", "dash")):
                with self.subTest(form=form, skill=skill):
                    self.click(f"practice_skill_{i}")
                    # Point-blank shots may already have hit and disappeared after one tick.
                    if skill == "shoot" or (form == "feedback" and skill == "special"):
                        self.assertTrue(any(shot["form"] == form for shot in g.pshots))
                    self.tick()
                    tried.add((form, skill))
                    self.assertIn((form, skill), g.practice_tried)
                    if skill == "guard":
                        self.assertEqual(g.p.guard, game.GUARD[form])
                    else:
                        self.assertGreater(g.p.cd[skill], 0)
                    if skill == "melee":
                        self.assertIsNotNone(g.pending_melee)
                    self.tick(60)
        self.assertEqual(len(tried), 35)
        self.assertEqual(g.practice_tried, tried)

    def test_skill_clicked_during_switch_belongs_to_new_form_only(self):
        self.click("practice")
        self.click("cycle_speed")
        self.click("practice_form_waybig")
        self.tick(12)
        self.assertAlmostEqual(self.g.t, .1)
        self.assertIsNotNone(self.g.trans)
        self.click("practice_skill_4")
        self.assertFalse(self.g.practice_tried)
        self.settle("waybig")
        self.tick(2)
        self.assertEqual(self.g.practice_tried, {("waybig", "dash")})
        self.assertGreater(self.g.p.cd["dash"], 0)

    def test_practice_is_bounded_and_has_no_campaign_timer_or_damage_limit(self):
        self.click("practice")
        self.press(pygame.K_1)
        self.settle("swampfire")
        g = self.g
        self.tick(60 * (game.FORMS["swampfire"]["dur"] + 2), move=1, rg="PINCH")
        self.assertEqual(g.p.form, "swampfire")
        self.assertLess(g.p.x, game.CREW_X[0])
        self.assertIsNone(g.story_prompt)
        self.assertFalse(g.story.journal)
        self.assertFalse(any(g.story.crew))
        g.hurt_player(999)
        self.tick()
        self.assertEqual(g.mode, "play")
        self.assertGreater(g.p.hp, 0)
        self.assertFalse(self.save.exists())

    def test_training_boss_respawns_instead_of_triggering_final_signal(self):
        self.click("practice")
        g = self.g
        for _ in range(len(game.ESPEC)):
            if g.practice_enemy_kind == "boss":
                break
            self.click("cycle_enemy")
        boss = g.enemies[0]
        self.assertEqual(boss.kind, "boss")
        g.damage_enemy(boss, boss.max * 5, heavy=True)
        self.tick(180)
        self.assertFalse(g.victory)
        self.assertEqual((g.mode, g.v41_screen), ("play", "practice"))
        self.assertIsNone(g.story_prompt)
        self.assertTrue(any(e.kind == "boss" and e.hp > 0 for e in g.enemies))
        self.assertFalse(self.save.exists())

    def test_reset_and_lobby_keep_selected_equipment_and_campaign_separate(self):
        self.click("campaign")
        self.click("intro_listen")
        self.tick()
        self.assertTrue(self.g.save_current_checkpoint())
        before = self.save.read_bytes()
        self.lobby()
        g = self.g
        self.click("practice")
        self.click("cycle_enemy")
        target = g.practice_enemy_kind
        self.assertNotEqual(target, "walker")
        self.click("practice_form_bigchill")
        self.settle("bigchill")
        self.click("practice_skill_0")
        self.tick()
        self.click("practice_reset")
        self.settle("bigchill")
        self.assertEqual([e.kind for e in g.enemies], [target])
        self.assertFalse(g.pshots or g.ebullets)
        self.assertEqual(g.practice_tried, {("bigchill", "shoot")})
        self.click("back_lobby")
        self.assertEqual(g.v41_screen, "lobby")
        self.assertFalse(g.practice_mode or g.save_mgr.practice_mode)
        self.assertEqual(self.save.read_bytes(), before)
        self.assertTrue(g.load_saved_checkpoint())
        self.assertEqual(g.story.opening, "listen")
        self.assertEqual(g.p.form, "human")

    def test_opening_buttons_select_distinct_radio_and_log_choices(self):
        replies = {}
        for choice in ("reply", "listen", "skip"):
            if replies:
                self.lobby()
            self.click("campaign")
            self.click("intro_" + choice)
            self.tick()
            g = self.g
            self.assertEqual((g.mode, g.v41_screen), ("play", "hud"))
            self.assertIsNone(g.story_prompt)
            self.assertEqual(g.story.opening, choice)
            self.assertTrue(g.story.journal)
            if choice != "skip":
                self.assertTrue(g.radio_lines)
                self.assertTrue(all(line in g.story.journal for line in g.radio_lines))
                replies[choice] = tuple(g.radio_lines)
        self.assertNotEqual(replies["reply"], replies["listen"])

    def test_keyboard_choice_and_reading_journal_freezes_radio(self):
        self.click("campaign")
        self.press(pygame.K_RIGHT)
        self.press(pygame.K_RETURN)
        self.tick()
        g = self.g
        self.assertEqual((g.story.opening, g.mode), ("listen", "play"))
        self.assertGreater(g.radio_t, 0)
        self.press(pygame.K_TAB)
        self.assertTrue(g.show_journal)
        paused = (g.t, g.p.x, g.radio_t)
        self.tick(300, move=1)
        self.assertEqual((g.t, g.p.x, g.radio_t), paused)
        self.click("journal_close")
        self.tick()
        self.assertFalse(g.show_journal)
        self.assertGreater(g.t, paused[0])
        self.assertLess(g.radio_t, paused[2])

    def test_walking_broadcast_is_heard_and_logged_once_across_reload(self):
        self.click("campaign")
        self.click("intro_skip")
        g = self.g
        self.tick(65, move=1)
        self.assertGreaterEqual(g.p.x, 330)
        dock = TEXT["travel"]["dock"]
        self.assertEqual(g.radio_lines, dock)
        self.assertTrue(g.save_current_checkpoint())
        self.assertTrue(g.load_saved_checkpoint())
        self.tick(65, move=1)
        self.assertGreaterEqual(g.p.x, 330)
        self.assertFalse(g.radio_lines or g.story_pages)
        for line in dock:
            self.assertEqual(g.story.journal.count(line), 1)

    def test_radio_depends_on_who_was_rescued(self):
        for rescue in (True, False):
            with self.subTest(rescue=rescue):
                story = Story()
                story.choose("intro")
                story.choose("linh", 0 if rescue else 1)
                travel = TEXT["travel"]
                self.assertIn(travel["backup" if rescue else "alone"], story.travel(1650))
                story.choose("power")
                story.choose("minh", 0 if rescue else 1)
                self.assertFalse(story.travel(3700))
                story.choose("gate")
                self.assertIn(travel["witness" if rescue else "warning"], story.travel(3700))
                self.assertFalse(Story.from_dict(story.snapshot()).travel(3700))

    def test_last_transmission_changes_each_rescue_ending(self):
        for crew in product((False, True), repeat=3):
            with self.subTest(crew=crew):
                story = Story()
                story.choose("intro")
                story.choose("linh", int(not crew[0]))
                story.choose("power")
                story.choose("minh", int(not crew[1]))
                story.choose("gate")
                story.choose("an", int(not crew[2]))
                story.choose("arena", int(not all(crew)))
                quiet = Story.from_dict(story.snapshot())
                story.choose("signal", 0)
                quiet.choose("signal", 1)
                self.assertNotEqual(story.ending(), quiet.ending())
                for route in (story, quiet):
                    self.assertIn(f"{sum(crew)}/3", route.ending()[0])
                    self.assertTrue(all(line in route.journal for line in route.ending()))
                    self.assertEqual(Story.from_dict(route.snapshot()).ending(), route.ending())

    def test_pod_prompts_once_and_deferred_rescue_can_be_revisited(self):
        self.click('campaign')
        self.click('intro_skip')
        g = self.g
        g.p.x = game.CREW_X[0] - 73
        self.tick()
        self.assertEqual(g.story_prompt['key'], 'linh')
        self.press(pygame.K_RIGHT)
        self.press(pygame.K_RETURN)
        self.tick(20)
        self.assertIsNone(g.story_prompt)
        self.assertFalse(g.crew[0])
        self.tick(rg='PINCH')
        self.click('choice_0')
        self.tick()
        self.assertTrue(g.crew[0])
        self.assertGreaterEqual(g.score, 500)
        self.press(pygame.K_ESCAPE)
        self.click('pause_lobby')
        self.click('campaign')
        saved = self.save.read_bytes()
        self.press(pygame.K_BACKSPACE)
        self.assertEqual(self.save.read_bytes(), saved)
        self.click('continue_campaign')
        self.assertTrue(g.crew[0])
        self.assertEqual(g.story.opening, 'skip')

    def test_v3_does_not_overwrite_a_v41_campaign(self):
        self.click('campaign')
        self.click('intro_listen')
        self.tick()
        original = self.save.read_bytes()
        legacy = game.Game(self.screen, game.MouseInput(), save_path=self.save)
        legacy.mode = 'play'
        legacy.update(1 / 60, self.idle)
        self.assertFalse(legacy.save_current_checkpoint())
        self.assertEqual(self.save.read_bytes(), original)

    def test_journal_page_navigation_returns_to_original_prompt(self):
        self.click('campaign')
        self.click('intro_listen')
        g = self.g
        g.open_story_prompt('linh')
        self.click('choice_0')
        g.open_story_prompt('power')
        frozen = g.t, g.mask_t, g.p.hp
        self.click('open_journal')
        self.click('journal_older')
        self.tick(61, move=1)
        self.assertEqual(g.journal_page, 1)
        self.click('journal_newer')
        self.assertEqual(g.journal_page, 0)
        self.press(pygame.K_ESCAPE)
        self.assertEqual(g.story_prompt['key'], 'power')
        self.assertEqual(frozen, (g.t, g.mask_t, g.p.hp))
        self.click('choice_1')
        self.assertTrue(g.story.scan and g.story.fan)

    def test_confirming_a_new_run_keeps_a_previous_checkpoint(self):
        self.click('campaign')
        self.click('intro_listen')
        self.tick()
        self.press(pygame.K_ESCAPE)
        self.click('pause_lobby')
        self.click('campaign')
        self.click('intro_reply')
        self.tick()
        previous = game.SaveManager(self.save.with_suffix('.previous.json'))
        self.assertEqual(previous.load_checkpoint()['story_obj'].opening, 'listen')
        self.assertEqual(self.g.save_mgr.load_checkpoint()['story_obj'].opening, 'reply')
