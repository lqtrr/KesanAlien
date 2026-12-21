import unittest
from unittest.mock import patch
from test_cam_v3 import camera, frame, game, pygame


class Edges(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((game.W,game.H))

    def setUp(self):
        self.cam = camera()
        self.g = game.Game(self.screen, self.cam)
        self.g.mode = 'play'
        self.g.enemies = []
        self.p = self.g.p
        self.p.x = 500

    def test_loss_while_paused_clears_pending_actions(self):
        g,p = self.g,self.p
        g.do_melee()
        g.gate_hold = g.gas_hold = g.arm_t = g.sel_hold = .35
        p.guard, p.vx, p.dash_t = 'shield', 300, .15
        g.paused = True
        self.cam.state = frame(has_R=False)
        g.update(1/60,self.cam.poll([]))
        self.assertFalse(any((g.pending_melee, g.gate_hold, g.gas_hold, g.arm_t,
                              g.sel_hold, p.vx, p.dash_t, p.guard)))

    def test_stalled_camera_at_30_and_60(self):
        for fps in (30,60):
            g,p = self.g,self.p
            p.form,p.form_t='bigchill',10
            self.cam.state=frame(captured_at=20, move=1, rg='GUN', wrist_y=.2, aim_vec=(1,0))
            for i in range(fps//2):
                with patch('time.monotonic', return_value=20+i/fps):
                    s=self.cam.poll([])
                g.update(1/fps,s)
                if s['warning']:
                    self.assertEqual((p.vx,p.vy,p.dash_t),(0,0,0))
                    break
            self.assertTrue(s['warning'])
            self.assertLessEqual(i/fps,.3)
            self.cam.state = frame()
            self.assertFalse(self.cam.poll([])['warning'])

    def test_gate_and_oxygen_without_objects(self):
        g,p = self.g,self.p
        self.cam.state = frame(rg='PINCH')
        p.x=game.GAS[0]-30
        for _ in range(36): g.handle_player(1/60,self.cam.poll([]))
        self.assertGreater(g.mask_t,7)
        self.cam.state = frame()
        g.handle_player(1/60,self.cam.poll([]))
        self.cam.state = frame(rg='PINCH')
        p.x=game.GATE_X-80
        for _ in range(30): g.handle_player(1/30,self.cam.poll([]))
        self.assertTrue(g.level.gate_open)
        self.assertFalse(any(g.crew))

    def test_gate_yolo_error_and_keyboard(self):
        for provider,objects in ((self.cam,set()), (self.cam,{'remote'}), (game.MouseInput(),{'book'})):
            g=self.g
            g.reset()
            g.inp=provider
            g.p.x=game.GATE_X-60
            s=provider.poll([])
            s.update(objects=objects, rg='NONE' if objects else 'PINCH', yolo_warning='' if objects else 'error')
            for _ in range(60): g.handle_player(1/60,s)
            self.assertTrue(g.level.gate_open)

    def test_left_and_right_melee_reach(self):
        for form,(reach,*_) in game.MELEE.items():
            self.p.form=form
            self.p.face=1
            right=self.g.melee_box(reach)
            self.p.face=-1
            left=self.g.melee_box(reach)
            self.assertEqual(left.left,1000-right.right)
            self.assertEqual(left.right,1000-right.left)

    def test_chain_uses_secondary_armor(self):
        g,p=self.g,self.p
        p.form,p.form_t='feedback',10
        e,b=game.Enemy('brute',530),game.Enemy('boss',670)
        b.phase=2
        g.enemies=[e,b]
        g.do_dash()
        for _ in range(16): g.handle_player(1/60,self.cam.poll([]))
        self.assertAlmostEqual(b.max-b.hp,4*.6*.25)

    def test_dash_last_step_hits(self):
        g,p=self.g,self.p
        p.form,p.form_t='humungousaur',10
        e=game.Enemy('walker',757)
        e.hp=100
        g.enemies=[e]
        g.do_dash()
        for _ in range(16): g.handle_player(1/60,self.cam.poll([]))
        self.assertEqual(e.hp,92)

    def test_real_sprites_and_melee_render(self):
        g,p=self.g,self.p
        for form in game.FORMS:
            for action,count in game.SPRITE_FRAME_COUNTS.items():
                frames=game.load_animation_frames(form,action)
                self.assertTrue(frames,(form,action))
                self.assertEqual(len({frame.get_size() for frame in frames}),1,(form,action))
                if action=='run' and form in game.SPRITE_PACK_CLIPS:
                    self.assertEqual(len(frames),len(game.SPRITE_PACK_CLIPS[form][action]),(form,action))
                else:
                    self.assertEqual(len(frames),count,(form,action))
            for fps,face,start in ((30,-1,4.23),(60,1,9.35),(60,-1,0)):
                g.reset()
                p=g.p
                p.x=500
                p.form,p.form_t,p.face=form,10,face
                g.t=start
                e=game.Enemy('brute',p.x+face*40)
                e.hp=100
                g.enemies=[e]
                with patch.object(g,'burst'), patch.object(game,'make_animated_sprite',wraps=game.make_animated_sprite) as render:
                    g.do_melee()
                    g.draw_player(0,0)
                    self.assertEqual(render.call_args.args[-1],0)
                    for _ in range(int(.34*fps)):
                        self.cam.state = frame()  # GPU/PNG loading time isn't camera time.
                        g.update(1/fps,self.cam.poll([]))
                        g.draw_player(0,0)
                        if e.hp<100: break
                    self.assertLess(e.hp,100)
                    self.assertEqual(render.call_args.args[-1],4 if form=='human' else 5)
        idles = {pygame.image.tostring(game.load_animation_frames(form,'idle')[0], 'RGBA')
                 for form in game.FORMS}
        self.assertEqual(len(idles), 7)

    def test_run_phase_follows_travel_and_render_surfaces_are_reused(self):
        results=[]
        for fps in (30,60):
            self.g.reset()
            self.g.p.x=500
            for _ in range(fps):
                self.cam.state=frame(move=1)
                self.g.update(1/fps,self.cam.poll([]))
            results.append((self.g.p.x,self.g.p.anim))
        self.assertAlmostEqual(results[0][0],results[1][0],delta=8)
        self.assertAlmostEqual(results[0][1],results[1][1],delta=.04)
        for form in ('swampfire','humungousaur','bigchill','feedback','waybig'):
            a=game.make_animated_sprite(form,'run',.2,100,1)[0]
            b=game.make_animated_sprite(form,'run',.2,100,1)[0]
            self.assertIs(a,b)
            frames=game.load_animation_frames(form,'run')
            sizes={game.make_animated_sprite(form,'run',i*.11,100,1)[0].get_size()
                   for i in range(len(frames))}
            self.assertEqual(len(sizes),1,form)

    def test_ranged_fire_has_its_own_attack_state(self):
        g,p=self.g,self.p
        p.form,p.form_t='swampfire',10
        g.do_fire()
        self.assertEqual(g.anim_action,'shoot')
        self.assertEqual(g.action_frame(),0)
        self.assertEqual(len(game.load_animation_frames('swampfire','shoot')),8)

    def test_whiff_and_interruption(self):
        g=self.g
        g.do_melee()
        for _ in range(12): g.update(1/60,self.cam.poll([]))
        self.assertFalse(g.shake or g.parts or g.pending_melee)
        g.do_melee()
        g.start_transform('feedback')
        self.assertIsNone(g.pending_melee)

    def test_badge_slot(self):
        self.p.x=game.CREW_X[1]-50
        self.assertTrue(pygame.Rect(10,449,223,82).contains(self.g.draw_hud(self.cam.poll([]))['badge']))

    def test_audio_once_on_swap_and_revert(self):
        with patch.object(game,'play_form') as play:
            for form in game.FINGER_FORM.values():
                self.g.start_transform(form)
                while self.g.trans: self.g.update_trans(1/60)
                self.g.start_revert()
                while self.g.trans: self.g.update_trans(1/60)
            self.assertEqual([c.args[0] for c in play.call_args_list],
                             [s for f in game.FINGER_FORM.values() for s in (f,'human')])


if __name__=='__main__': unittest.main()
