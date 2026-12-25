import sys
import os; D=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,D); sys.path.insert(0,os.path.dirname(D))
from smoke_test import *
import cv2
ctx,mgr,pipe,dbg=build("camera"); ctx.screen=pygame.Surface((config.W,config.H))
def start(idx):
    mgr.go_menu(); mgr.start_game(idx); frame(ctx,mgr,dbg,[key(pygame.K_SPACE)])
    for _ in range(200): frame(ctx,mgr,dbg)
    return mgr.game
def at(sx,sy,**kw): return make_hand(1-sx/config.W+0.03, sy/config.H, **kw)
names=[c.key for c in mgr.classes]
# butterflies: still open hand at center
g=start(names.index("butterflies"))
for i in range(900):
    if i%2==0: pipe.set([at(640,360,open_hand=True)])
    frame(ctx,mgr,dbg)
print("butterflies landed:", g.landed)
# physics rain: ramp via pinch-drag, then check balls deflected + stroke exists
g=start(names.index("physics_rain"))
for i in range(120):
    x=300+i*5; y=300+i*1.0
    if i%2==0: pipe.set([at(x,y,pinch=True)])
    frame(ctx,mgr,dbg)
pipe.set([at(900,100)]); 
for _ in range(120): frame(ctx,mgr,dbg)
print("strokes:", len(g.strokes), "pts:", len(g.strokes[0]['pts']) if g.strokes else 0)
# note detection on synthetic frame: yellow rectangle at camera (0.3..0.4, 0.4..0.55)
from vision.objects import detect_notes
fr=np.zeros((480,640,3),np.uint8); cv2.rectangle(fr,(190,200),(260,270),(0,230,255),-1)  # BGR yellow
polys=detect_notes(fr,ctx.calib,config.W,config.H)
print("notes found:", len(polys), polys[0].mean(axis=0).round(0) if polys else None)
# rhythm: tap every note on time
g=start(names.index("rhythm_wall")); g.reset(); mgr.set_state("playing")
hits0=0
for i in range(int(25/DT)):
    # find nearest pending note, move finger to its lane around hit time, else away
    tgt=None
    for n in g.notes:
        if n["state"]==0 and -0.02<=n["t"]-g.clock<=0.25: tgt=n;break
    if tgt: cx,_=g.lane_x(tgt["lane"]); pipe.set([at(cx,g.bar_y)]) 
    else: pipe.set([at(640,150)])
    frame(ctx,mgr,dbg)
print("rhythm hits:", g.hits, "scores", g.scores)
# memory pads
g=start(names.index("memory_pads")); g.reset(); mgr.set_state("playing")
for i in range(int(40/DT)):
    if g.state=="input":
        x,y,r=g.pad_pos(g.seq[g.idx]); pipe.set([at(x,y)])
    else: pipe.set([at(640,330)])
    frame(ctx,mgr,dbg)
    if mgr.state!="playing": break
print("memory pads seq len:", len(g.seq), "score", g.scores, "state", mgr.state)
# memory pads: wrong pad -> game over
g=start(names.index("memory_pads")); g.reset(); mgr.set_state("playing")
for i in range(int(20/DT)):
    if g.state=="input":
        wrong=(g.seq[g.idx]+1)%4; x,y,r=g.pad_pos(wrong); pipe.set([at(x,y)])
    else: pipe.set([at(640,330)])
    frame(ctx,mgr,dbg)
    if mgr.state=="results": break
print("wrong pad ->", mgr.state, mgr.game.result_title, mgr.game.result_lines)
# menu page toggle
mgr.go_menu(); frame(ctx,mgr,dbg); frame(ctx,mgr,dbg,[key(pygame.K_l)]); frame(ctx,mgr,dbg)
print("menu page", mgr.menu.page, "tiles", list(mgr.menu.rects))
