"""Drive real game handlers using a disposable profile and the dummy audio device."""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault('SDL_VIDEODRIVER','dummy')
os.environ.setdefault('SDL_AUDIODRIVER','dummy')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pygame
import ke_san_alien_contra as game


class EventTiming(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        pygame.init()
        screen = pygame.display.set_mode((game.W,game.H))
        self.g = game.Game(screen, game.MouseInput(), v41_mode=True, save_path=Path(temp.name)/'campaign.json')
        self.addCleanup(pygame.mixer.stop)
        self.idle = self.g.inp.poll([])
        self.g.mode, self.g.v41_screen = 'play','hud'
        self.g.enemies.clear()

    def check(self, names, fn):
        old = dict(self.g.audio._event_play_count)
        pygame.mixer.stop()
        fn()
        for k in names.split():
            self.assertGreater(self.g.audio._event_play_count.get(k,0), old.get(k,0),k)

    def test_forms(self):
        g = self.g
        for f in game.FORMS:
            g.p.form = f
            g.p.form_t = 30
            g.p.charge = 100
            self.check(f+'_charge', g.do_special)
            self.check(f+'_release',lambda:g.update(.18,self.idle))
            self.check(f+'_hit',lambda:g.damage_enemy(game.Enemy('walker',500),1))
            g.p.cd['special'] = .01
            self.check(f+'_cooldown',lambda:g.handle_player(.02,self.idle))
        self.check('transform',lambda:g.start_transform('swampfire'))

    def test_story(self):
        g=self.g
        self.check('env_engine', lambda:g.update(.38,self.idle))
        g.open_story_prompt('intro')
        self.check('knock_mystery', lambda:g.update(2.51,self.idle))
        self.check('ui_cancel checkpoint',lambda:g.commit_story_choice(0,skip=True))
        g.open_story_prompt('linh')
        self.check('pod_open teammate_rescued linh_power_start checkpoint ui_confirm',lambda:g.commit_story_choice(0))
        g.p.x = game.Repair.x
        self.check('linh_targeted linh_power_progress',lambda:g.repair.tick(g,1.,game.Enemy))
        e=g.enemies[-1]
        e.x=g.p.x-60
        g.repair.covered=True
        self.check('linh_guard_block', lambda:g.repair.advance(g,e,.01))
        e=game.Enemy('walker',g.p.x+18)
        g.repair.covered=False
        self.check('linh_hit',lambda:g.repair.advance(g,e,.01))
        g.repair.elapsed=g.repair.duration
        self.check('linh_power_complete',lambda:g.update(.02,self.idle))
        g.pinch_used=False
        g.p.x=game.LAMP_X
        self.check('lamp_reply',lambda:g.handle_player(.02,dict(self.idle,rg='PINCH')))
        g.pinch_used=False
        g.p.x=2250
        self.check('oxygen_pickup',lambda:g.handle_player(.02,dict(self.idle,rg='PINCH')))
        self.check('power_progress',lambda:g.open_story_prompt('power'))
        self.check('power_complete',lambda:g.commit_story_choice(0))
        self.check('env_alarm',lambda:g.open_story_prompt('gate'))
        self.check('door_open',lambda:g.commit_story_choice(0))
        g.story_pages=[game.STORY_TEXT['pages']['transmitter']]
        self.check('fake_ben_signal',g._pop_next_radio)

    def test_boss(self):
        g=self.g
        g.p.x=game.JAMMER_X
        g._activate_boss()
        self.check('env_cold boss_phase1', lambda:g.update(.38,self.idle))
        self.check('jammer_activate',lambda:g.handle_player(.02,dict(self.idle,rg='PINCH')))
        g.boss.phase=2
        g.boss.cd2 = g.boss.windup = 0.
        self.check('boss_telegraph', lambda:g.boss.update(.016,g))
        self.assertEqual(g.boss.telegraph,.80)
        self.assertEqual(g.boss.lunge,0.)
        self.check('boss_phase2',lambda:g.update(.02,self.idle))
        self.check('boss_finisher',lambda:g.damage_enemy(g.boss,999,heavy=True))
        g.open_story_prompt('signal')
        self.check('victory',lambda:g.commit_story_choice(0))

    def test_menu_loss(self):
        g=self.g
        self.check('ui_pause',lambda:g.handle_v41_event(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_p)))
        g.paused=False
        g.p.hp=0
        self.check('defeat',lambda:g.update(.016,self.idle))
        g.mode, g.v41_screen = 'menu','start'
        g.draw(self.idle)
        button = next(b for b in g.ui.buttons if b.enabled)
        self.check('ui_select',lambda:g.handle_v41_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN,button=1,pos=button.rect.center)))

