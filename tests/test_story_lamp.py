"""Checkpoint continuity and the sister signal at the lamp."""
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from story_v41 import PODS, Story, TEXT


class LampStoryTests(unittest.TestCase):
    def test_lamp_survives_checkpoint_without_opening_an(self):
        story = Story()
        original = story.scene('an')
        self.assertEqual(story.answer_lamp(), TEXT['pages']['lamp'])
        restored = Story.from_dict(story.snapshot())
        self.assertTrue(restored.lamp_answered)
        self.assertNotEqual(restored.scene('an'), original)
        self.assertFalse(restored.crew[2])
        self.assertFalse(restored.answer_lamp())
        restored.choose('arena', 1)
        self.assertFalse(restored.block_summon())
        self.assertFalse(Story(arena=True).answer_lamp())

    def test_old_and_new_broadcast_markers_are_consumed(self):
        for x, key in [(350, 'dock'), (1700, 'lab'), (3800, 'distress')]:
            story = Story(gate_open=True)
            self.assertTrue(story.travel(x))
            story.journal.clear()
            self.assertFalse(Story.from_dict(story.snapshot()).travel(x))
            old = Story(gate_open=True, journal=[TEXT['legacy'][key]])
            self.assertFalse(old.travel(x))

    def test_revisiting_pods_changes_dialogue_and_reunites_sisters_either_way(self):
        for name in PODS:
            story = Story()
            original = story.scene(name)
            story.choose(name, 1)
            restored = Story.from_dict(story.snapshot())
            self.assertNotEqual(restored.scene(name)['lines'], original['lines'])
            self.assertTrue(restored.choose(name)['changed'])
        for first, second in [('an', 'linh'), ('linh', 'an')]:
            story = Story()
            self.assertNotIn(TEXT['pages']['sisters'], story.choose(first)['pages'])
            self.assertIn(TEXT['pages']['sisters'], story.choose(second)['pages'])

    def test_all_rescue_masks_with_alternate_openings_signals_and_lamp(self):
        for crew, opening, lamp, signal in product(product([False, True], repeat=3),
                                                   ['reply', 'listen', 'skip'], (0, 1), (0, 1)):
            with self.subTest(crew=crew, opening=opening, lamp=lamp, signal=signal):
                story = Story()
                story.choose('intro', int(opening == 'listen'), skip=opening == 'skip')
                story.choose('linh', int(not crew[0]))
                if lamp:
                    story.answer_lamp()
                story.choose('power')
                story.choose('minh', int(not crew[1]))
                story.choose('gate')
                story.choose('an', int(not crew[2]))
                for name in TEXT['scenes']:
                    scene = story.scene(name)
                    self.assertEqual(len(scene['choices']), len(scene['hints']))
                    self.assertLessEqual(len(scene['lines']), 2)
                result = story.choose('arena', int(not all(crew)))
                self.assertIn(TEXT['pages']['arena_' + opening], result['pages'])
                story.heal(10)
                story.block_summon()
                ref = {(False, False): 'quiet', (True, False): 'minh',
                       (False, True): 'an', (True, True): 'both'}[crew[1:]]
                self.assertIn(TEXT['aftermath'][ref], story.scene('signal')['lines'])
                story.choose('signal', signal)
                restored = Story.from_dict(story.snapshot())
                self.assertEqual(restored.ending(), story.ending())
                if all(crew):
                    self.assertIn(TEXT['memories']['lamp' if lamp else opening], story.ending()[1])
