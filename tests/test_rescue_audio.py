# Audio cues for the Linh protection encounter. These tests use a fake game.
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from v41_rescue import Repair

class RescueAudio(unittest.TestCase):
    def setUp(self):
        self.audio = Mock()
        self.audio.play_event = Mock(return_value=True)
        self.game = SimpleNamespace(
            p=SimpleNamespace(x=Repair.x, y=440, guard=None),
            enemies=[],
            audio=self.audio,
            damage_enemy=lambda enemy, amount, heavy=False: setattr(enemy, "hp", 0),
            sprites=SimpleNamespace(remove_actor=Mock()),
        )

    def _enemy(self, x):
        return SimpleNamespace(
            x=x, y=440, hp=4, dx=0.0, t=0.0, flash=0.0, burn=0.0,
            btick=0.0, freeze=0.0, face=1, uid=f"e{x}",
        )

    def test_wave_spawn_warns_that_linh_is_targeted(self):
        repair = Repair("normal")
        repair.tick(self.game, 0.70, lambda kind, x: self._enemy(x))
        self.audio.play_event.assert_any_call("linh_targeted")

    def test_progress_pulse_is_throttled_to_one_per_second(self):
        repair = Repair("normal")
        repair.tick(self.game, 1.01, lambda kind, x: self._enemy(x))
        repair.tick(self.game, 0.12, lambda kind, x: self._enemy(x))
        progress = [call for call in self.audio.play_event.call_args_list
                    if call.args and call.args[0] == "linh_power_progress"]
        self.assertEqual(len(progress), 1)

    def test_guard_and_hit_have_separate_feedback(self):
        repair = Repair("normal")
        self.game.p.guard = "shield"
        blocked = self._enemy(Repair.x - 60)
        repair.covered = True
        repair.advance(self.game, blocked, 0.01)
        self.audio.play_event.assert_any_call("linh_guard_block", 0.9)

        self.game.p.guard = None
        repair.covered = False
        hit = self._enemy(Repair.x + 20)
        repair.advance(self.game, hit, 0.01)
        self.audio.play_event.assert_any_call("linh_hit")

if __name__ == "__main__":
    unittest.main()
