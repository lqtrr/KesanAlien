import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import os, random, traceback
os.environ["SDL_VIDEODRIVER"]="dummy"; os.environ["SDL_AUDIODRIVER"]="dummy"
import pygame
import ke_san_alien_contra as K
pygame.init(); screen=pygame.display.set_mode((K.W,K.H))
class Fake: name="WEBCAM"
def S(**k):
    d=dict(has_L=True,has_R=True,move=0,fly=0,jump=False,aim_vec=(1,0),rg="NONE",lg="NONE",fingers=-1,r_swipe=False,
           both_fists=False,preview=None,fps=30,calib=False,aim_mouse=None,objects=set()); d.update(k); return d
random.seed(5)
forms=["swampfire","humungousaur","bigchill","feedback","waybig","alienx"]
shots=[]
for f in forms:
    g=K.Game(screen,Fake()); g.mode="play"; g.p.x=700; g.cam=500
    g.enemies=[K.Enemy("walker",900),K.Enemy("brute",1000),K.Enemy("flyer",850),K.Enemy("stealth",800)]
    g.p.energy=100
    g.start_transform(f)
    seq=[]
    for i in range(130):
        g.update(1/60,S()); g.draw(S())
        if i in (15,45,75,100): seq.append(screen.copy())
    assert g.p.form==f and g.trans is None, (f,g.p.form)
    shots.append(seq)
    # exercise all abilities
    if f=="feedback": g.p.charge=80
    for rg in ("GUN","FIST","V","OPEN"):
        for i in range(40):
            s=S(rg=rg, aim_vec=(1,0) if i%2 else (1,-1), fly=-1 if f=="bigchill" else 0)
            g.update(1/60,s); g.draw(s)
    for i in range(30):
        s=S(r_swipe=(i==0),rg="OPEN"); g.update(1/60,s); g.draw(s)
    for i in range(20):
        s=S(jump=(i==0)); g.update(1/60,s); g.draw(s)
    # revert after duration
    g.p.form_t=0.01
    for i in range(120): g.update(1/60,S()); g.draw(S())
    assert g.p.form=="human",(f,g.p.form)
    print(f,"ok  hp",round(g.p.hp),"kills",g.kills)
# contact sheet: 6 forms x 4 frames, scaled
sheet=pygame.Surface((4*320,6*180))
for r,seq in enumerate(shots):
    for c,im in enumerate(seq):
        sheet.blit(pygame.transform.smoothscale(im,(320,180)),(c*320,r*180))
pygame.image.save(sheet,"sheet_trans.png")
# sprites sheet
sp=pygame.Surface((7*170,200)); sp.fill((20,24,40))
for i,f in enumerate(["human"]+forms):
    s,feet=K.make_sprite(f,1.0+i,True,(1,0),110 if f!="waybig" else 150,1)
    sp.blit(s,(i*170+85-s.get_width()/2,190-feet+0))
pygame.image.save(sp,"sheet_sprites.png")
# a gameplay shot mid-level
g=K.Game(screen,Fake()); g.mode="play"; g.p.x=2700; g.cam=2400; g.chapter=1
g.enemies=[K.Enemy("walker",2900),K.Enemy("stealth",2800),K.Enemy("flyer",2950)]
for i in range(60): g.update(1/60,S(rg="GUN")); g.draw(S(rg="GUN"))
pygame.image.save(screen,"shot_play.png")
print("ALL FORMS OK")
