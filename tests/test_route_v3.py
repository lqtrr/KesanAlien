"""Play using two-hand states with no objects, healing cheats or forced energy."""
import random
import unittest
from test_cam_v3 import camera, frame, game, pygame


class Route(unittest.TestCase):
    def test_webcam_without_yolo(self):
        random.seed(3)
        pygame.init()
        cam = camera()
        g = game.Game(pygame.display.set_mode((game.W, game.H)), cam)
        started = transformed = False
        for tick in range(7200):
            p = g.p
            if g.mode == 'menu' or g.select_t and not g.wait_release:
                cmd = dict(lg='FIST', rg='FIST', move=-1, both_fists=True)
            elif g.wait_release:
                cmd = dict(lg='OPEN')
            elif p.form == 'human' and p.energy >= 100 and p.x >= 3200 and not g.trans:
                cmd = dict(lg='PINCH')
            else:
                moving = not g.boss or abs(g.boss.x-p.x)>230
                cmd = dict(move=int(moving), lg='GUN' if moving else 'OPEN', rg='GUN', aim_vec=(1,0))
                if g.boss:
                    cmd['aim_vec'] = (1 if g.boss.x>=p.x else -1, 0)
                if p.on_ground and any(0 < edge-p.x < 90 for _,edge in game.GROUND_SEGS[:-1]):
                    cmd.update(move=0, lg='V', jump=True)
                if any(not g.crew[i] and abs(cx-p.x)<100 for i,cx in enumerate(game.CREW_X)):
                    cmd.update(rg='PINCH', aim_vec=None)
                if not g.level.gate_open and abs(p.x-game.GATE_X)<85:
                    cmd.update(move=0, lg='OPEN',rg='PINCH',aim_vec=None)
            cam.state = frame(**cmd)
            s = cam.poll([])
            self.assertFalse(s['objects'])
            g.update(1/60, s)
            started |= g.mode == 'play'
            transformed |= p.form == 'alienx'
            if tick % 60 == 0 or g.mode in ('win','lose'):
                g.draw(s)
            if g.mode in ('win','lose'):
                break
        summary = (tick, g.mode, int(p.x), round(p.hp,1), p.energy, g.crew, g.level.gate_open,
                   transformed, g.kills, g.boss and g.boss.hp)
        print('webcam replay seed 3', summary)
        self.assertTrue(started and g.level.gate_open and transformed, summary)
        self.assertEqual(sum(g.crew), 3, summary)
        self.assertEqual(g.mode, 'win', summary)
        self.assertLessEqual(g.boss.hp, 0)
        self.assertGreater(p.hp, 0)


if __name__ == '__main__':
    unittest.main()
