import unittest
from test_cam_v3 import pygame, game as K


class Combat(unittest.TestCase):
    def scenario(self, form):
        pygame.init()
        g = K.Game(pygame.display.set_mode((K.W, K.H)), K.MouseInput())
        g.mode = 'play'
        g.p.x, g.p.form, g.p.form_t = 500, form, 10
        e = K.Enemy('brute', 530)
        e.hp = 100
        g.enemies = [e]
        return g, e, dict(g.inp.poll([]), aim_mouse=None, aim_vec=(1,0))

    def test_dash(self):
        for form, dmg in [('humungousaur', 8), ('feedback', 4), ('human', 0), ('bigchill', 0)]:
            with self.subTest(form=form):
                g, e, s = self.scenario(form)
                for turn in (1,2):
                    g.p.x, e.x = 500, 530
                    g.do_dash()
                    for _ in range(16): g.handle_player(1/60, s)
                    self.assertEqual(e.hp, 100 - turn*dmg)

    def test_zap_secondary_only_once(self):
        g, e, s = self.scenario('feedback')
        other = K.Enemy('brute', 645)
        other.hp = 100
        g.enemies.append(other)
        g.do_dash()
        for _ in range(16): g.handle_player(1/60, s)
        self.assertEqual(e.hp, 96)
        self.assertAlmostEqual(other.hp, 97.6)

    def test_contact_frame(self):
        for fps in (30,60):
            for form in K.FORMS:
                with self.subTest(form=form, fps=fps):
                    g,e,s = self.scenario(form)
                    g.t = 14.293
                    g.do_melee()
                    self.assertEqual(e.hp, 100)
                    hits = []
                    for _ in range(int(.36*fps)):
                        before = e.hp
                        g.update(1/fps,s)
                        if e.hp != before: hits.append(g.action_frame())
                    self.assertEqual(hits, [4 if form == 'human' else 5])

if __name__ == '__main__': unittest.main()
