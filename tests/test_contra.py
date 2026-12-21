import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import os, random, math, traceback
os.environ["SDL_VIDEODRIVER"]="dummy"; os.environ["SDL_AUDIODRIVER"]="dummy"
import pygame
import ke_san_alien_contra as K

# ---------- gesture unit tests ----------
def hand(ext, pinch=False, thumb=True):
    lm=[(0.5,0.9)]*21; lm=list(lm)
    lm[0]=(0.5,0.9); lm[9]=(0.5,0.65); lm[5]=(0.44,0.65)
    xs={"index":0.44,"middle":0.5,"ring":0.56,"pinky":0.62}
    for n,(tip,pip) in K.FINGERS.items():
        x=xs[n]; lm[pip]=(x,0.62); lm[tip]=(x,0.40) if ext[n] else (x,0.72)
    lm[17]=(0.62,0.7); lm[3]=(0.35,0.7)
    lm[4]=(0.44,0.41) if pinch else ((0.30,0.65) if thumb else (0.50,0.72))
    return lm
E=dict(index=1,middle=1,ring=1,pinky=1)
f=lambda **k:{**{x:0 for x in E},**k}
for exp,lm in {"OPEN":hand(E),"FIST":hand(f(),thumb=False),"GUN":hand(f(index=1)),"V":hand(f(index=1,middle=1)),"PINCH":hand(E,pinch=True)}.items():
    assert K.classify_static(lm)==exp,(exp,K.classify_static(lm))
assert K.count_fingers(hand(E))==5, K.count_fingers(hand(E))
assert K.count_fingers(hand(f(index=1),thumb=False))==1
assert K.count_fingers(hand(f(index=1,middle=1,ring=1),thumb=False))==3
assert K.count_fingers(hand(f(),thumb=False))==0
assert K.quantize8(1,0)==(1,0) and K.quantize8(0,-1)==(0,-1) and abs(K.quantize8(1,-1)[0]-0.7071)<1e-3
sd=K.SwipeDetector("y",0.16,0.30,0.55,sign=-1); hit=False
for i in range(10): hit|=sd.update((0.5,0.7-i*0.03),i*0.04)
assert hit
sd=K.SwipeDetector("y",0.16,0.30,0.55,sign=-1); assert not any(sd.update((0.5,0.4+i*0.03),i*0.04) for i in range(10))
print("gesture tests OK")

# ---------- game simulation ----------
pygame.init(); screen=pygame.display.set_mode((K.W,K.H))
class Fake: name="WEBCAM"
def S(**k):
    d=dict(has_L=True,has_R=True,move=0,fly=0,jump=False,aim_vec=None,rg="NONE",lg="NONE",fingers=-1,r_swipe=False,
           both_fists=False,preview=None,fps=30,calib=False,aim_mouse=None,objects=set())
    d.update(k); return d

def run_bot(seed, forms_plan):
    random.seed(seed)
    g=K.Game(screen,Fake()); g.mode="play"
    used=set(); frames=0; plan=list(forms_plan); jump_t=0
    while g.mode=="play" and frames<60*600:
        frames+=1; p=g.p
        s=S(move=1, aim_vec=(1,0))
        # nearest enemy ahead/behind
        near=[e for e in g.enemies if e.hp>0 and abs(e.x-p.x)<420]
        if near:
            e=min(near,key=lambda e:abs(e.x-p.x)); dx=e.x-p.x
            dy=(e.y-e.h/2)-(p.y-p.size[1]*.6)
            av=K.quantize8(dx,dy) or (1,0)
            s["aim_vec"]=av; s["rg"]="GUN"
            if abs(dx)<110: s["rg"]="FIST"
            if frames%200==0 and not g.trans: s["rg"]="V"
            if frames%137==0: s["r_swipe"]=True
            if abs(dx)<300 and frames%400>380: s["rg"]="OPEN"
            if e.kind=="stealth" and not g.visible(e): s["rg"]="V"
            if e.kind=="boss": s["move"]=0 if abs(dx)<300 else 1
        # jump over gaps / platforms
        if p.on_ground and frames%35==0: s["jump"]=True
        if p.form=="bigchill": s["fly"]=-1 if p.y>300 else 0
        # objects
        if K.GAS[0]<p.x<K.GAS[1]: s["objects"]={"bottle"}
        if abs(p.x-K.GATE_X)<280 and not g.level.gate_open: s["objects"]={"book"}; s["move"]=0 if abs(p.x-K.GATE_X)<80 else 1
        # rescue
        for i,cx in enumerate(K.CREW_X):
            if not g.crew[i] and abs(p.x-cx)<100: s["rg"]="PINCH"
        if g.trans is None and p.form!="human": used.add(p.form)
        if p.form=="human" and p.energy>=100 and plan and not g.trans and not g.select_cd:
            nxt=plan[0]
            if not g.select_t:
                s=S(lg="PINCH")
            elif g.wait_release:
                s=S(lg="OPEN")
            elif nxt=="alienx":
                s=S(objects={"cell phone"})
            else:
                s=S(fingers=next(i for i,v in K.FINGER_FORM.items() if v==nxt),rg="PINCH")
        elif g.trans and plan and g.trans['form']==plan[0]:
            plan.pop(0)
        try:
            g.update(1/60,s); g.draw(s)
        except Exception: traceback.print_exc(); raise
        # Feedback needs charge: skip. Cheat energy to cycle forms
        if p.form=="human" and frames%300==0 and p.energy<100: p.energy=100
        if p.hp<30: p.hp=100   # keep alive to exercise every section
    return g,frames,used

plan=["swampfire","humungousaur","bigchill","feedback","waybig","alienx"]
g,frames,used=run_bot(3,plan)
print("mode",g.mode,"frames",frames,"x",int(g.p.x),"kills",g.kills,"crew",g.crew,"gate",g.level.gate_open,"forms used",sorted(used),"score",g.score)
assert g.mode == "win"
assert used, "bot never confirmed a form"
assert g.level.gate_open, "gate not opened by object detection"
assert sum(g.crew)>=2
# (mỗi dạng được kiểm thử riêng trong test_forms.py)
print("sim OK")
