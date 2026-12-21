"""Run with Python 3.10+. No third-party dependencies."""
from alien_v4 import *
import struct, wave

def dimensions(p):
    with p.open("rb") as f:
        b=f.read(26)
    assert b[:8]==b"\x89PNG\r\n\x1a\n",p
    return struct.unpack(">II",b[16:24])
def main():
    total=events=0
    for k,a in CLIPS.items():
        n,c,s=a["frames"],a["columns"],a["cell"]
        path=ROOT/a["sheet"]
        assert dimensions(path)==(s*c,s*((n+c-1)//c)),k
        for i in range(n):
            assert dimensions(path.with_suffix("")/f"{i:02d}.png")== (s,s)
            total+=1
        if a["event_frame"] is not None:
            events+=1
            assert 0<=a["event_frame"]<n and a["event"]
            for dt in (.01,.033,.145,2.0):
                clock=Animation(k)
                fires=[]
                for i in range(int(clock.duration/dt)+5):
                    event=clock.advance(dt)
                    if event: fires.append(event)
                assert fires==[a["event"]],(k,fires)
            clock=Animation(k)
            clock.cancel()
            assert clock.advance(2.) is None
        if a["kind"]=="player" and a.get("effect"):
            assert a["effect"] in CLIPS and (ROOT/a["icon"]).is_file()
            assert sound_path(k).is_file()
    for actor in RULES["FORMS"]:
        for act in (*ACTIONS,"idle","move","jump","hit"):
            assert actor+"/"+act in CLIPS
        clock=Animation(actor+"/move")
        clock.advance(.12,dx=0)
        assert clock.frame==0
        clock.advance(.12,dx=45)
        assert clock.frame==3
    for actor in RULES["ESPEC"]:
        for act in ("idle","move","attack","hit","death"):
            assert actor+"/"+act in CLIPS
        assert sound_path(actor+"/attack").is_file()
    assert CLIPS["brute/attack"]["event_frame"]==4
    assert dimensions(ROOT/"world/full_map.png")== (WORLD["LEVEL_W"],WORLD["H"])
    assert len(WORLD["SPAWNS"])==17 and len(WORLD["CREW_X"])==3
    for x in WORLD["CREW_X"]+[WORLD["oxygen_terminal"]]:
        assert any(l<=x<r for l,r in WORLD["GROUND_SEGS"])
    for wav in (ROOT/"audio").glob("*.wav"):
        with wave.open(str(wav)) as stream:
            assert stream.getnframes()>0 and stream.getframerate()==22050
    print("PASS",len(CLIPS),"clips",total,"frames",events,"timed events")
if __name__=="__main__":
    main()
