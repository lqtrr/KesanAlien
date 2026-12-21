"""Focused checkpoint and resume tests using disposable save files only."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from v41_save import SaveManager, default_save_data, migrate_save_data
from story_v41 import Story


class CheckpointResumeTests(unittest.TestCase):
    def _manager(self):
        self.tmp = tempfile.TemporaryDirectory()
        return SaveManager(Path(self.tmp.name) / "copy_save.json")

    def tearDown(self):
        if hasattr(self, "tmp"):
            self.tmp.cleanup()

    def _story(self, crew=(False, False, False), *, arena=False):
        story = Story()
        story.crew = list(crew)
        story.arena = arena
        story.gate_open = bool(arena)
        return story

    def _save(self, mgr, **kwargs):
        base = dict(
            story=self._story(), chapter=0, checkpoint_x=120,
            player={"hp": 100, "energy": 0, "form": "human"},
            defeated_enemies=[], kills=0, score=0,
        )
        base.update(kwargs)
        return mgr.save_checkpoint(**base)

    def test_checkpoint_only_moves_forward_and_merges_defeated_state(self):
        mgr = self._manager()
        self.assertTrue(self._save(mgr, checkpoint_x=2240, chapter=1,
                                   defeated_enemies=["walker@700"], kills=1, score=100))
        # Returning to rescue Linh must not move the persisted respawn point back.
        self.assertTrue(self._save(mgr, checkpoint_x=990, chapter=0,
                                   story=self._story((True, False, False)),
                                   defeated_enemies=["flyer@1150"], kills=2, score=600))
        cp = mgr.load_checkpoint()
        self.assertEqual(cp["checkpoint_x"], 2240)
        self.assertEqual(cp["chapter"], 1)
        self.assertEqual(set(cp["defeated_enemies"]), {"walker@700", "flyer@1150"})
        self.assertEqual(cp["kills"], 2)
        self.assertEqual(cp["score"], 600)
        self.assertTrue(cp["story"]["crew"][0])

    def test_boss_phase_and_hp_resume_from_checkpoint(self):
        mgr = self._manager()
        arena = self._story((True, True, True), arena=True)
        self.assertTrue(self._save(mgr, story=arena, chapter=2,
                                   checkpoint_x=4640, boss_phase=1, boss_hp=2000))
        self.assertTrue(self._save(mgr, story=arena, chapter=2,
                                   checkpoint_x=4640, boss_phase=2, boss_hp=850))
        cp = mgr.load_checkpoint()
        self.assertEqual(cp["boss_phase"], 2)
        self.assertEqual(cp["boss_hp"], 850)
        # A later save from the same phase cannot restore a larger HP value.
        self.assertTrue(self._save(mgr, story=arena, chapter=2,
                                   checkpoint_x=4640, boss_phase=2, boss_hp=1200))
        self.assertEqual(mgr.load_checkpoint()["boss_hp"], 850)

    def test_linh_defense_checkpoint_restores_defense_state(self):
        mgr = self._manager()
        story = self._story((True, False, False))
        self.assertTrue(self._save(mgr, story=story, checkpoint_x=990,
                                   defend_linh=True, chapter=0))
        cp = mgr.load_checkpoint()
        self.assertEqual(cp["checkpoint_x"], 990)
        self.assertTrue(cp["defend_linh"])
        self.assertTrue(cp["story"]["crew"][0])

    def test_record_defeat_is_idempotent_and_survives_reload(self):
        mgr = self._manager()
        self.assertTrue(self._save(mgr, checkpoint_x=120))
        self.assertTrue(mgr.record_defeat("brute@2100", kills=1, score=100))
        self.assertFalse(mgr.record_defeat("brute@2100", kills=99, score=9999))
        reloaded = SaveManager(mgr.path)
        self.assertIn("brute@2100", reloaded.load_checkpoint()["defeated_enemies"])
        self.assertEqual(reloaded.load_checkpoint()["kills"], 1)
        self.assertEqual(reloaded.load_checkpoint()["score"], 100)

    def test_legacy_save_migrates_without_dropping_crew_progress(self):
        raw = {
            "version": "3.0",
            "checkpoint": 2420,
            "chapter": 1,
            "crew": [True, False, False],
            "score": 500,
            "kills": 3,
        }
        migrated, did_migrate = migrate_save_data(raw)
        self.assertTrue(did_migrate)
        self.assertEqual(migrated["schema_version"], "4.1")
        self.assertEqual(migrated["campaign"]["checkpoint_x"], 2420)
        self.assertTrue(migrated["campaign"]["has_checkpoint"])
        self.assertEqual(migrated["campaign"]["story"]["crew"], [True, False, False])
        self.assertEqual(migrated["campaign"]["boss_phase"], 0)

    def test_practice_mode_never_writes_disposable_campaign_copy(self):
        self.tmp = tempfile.TemporaryDirectory()
        path = Path(self.tmp.name) / "copy_save.json"
        path.write_text(json.dumps(default_save_data()), encoding="utf-8")
        before = path.read_bytes()
        mgr = SaveManager(path, practice_mode=True)
        self.assertFalse(self._save(mgr, checkpoint_x=2240))
        self.assertFalse(mgr.record_defeat("walker@700", kills=1, score=100))
        self.assertEqual(path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
