#!/usr/bin/env python3
"""Replays a decoded recording through a model of the Click on/off motion logic and reports
where the motor would have run. usage: python3 tools/replay.py MOTION.BIN"""
import sys; sys.path.insert(0,__file__.rsplit('/',1)[0])
from decode_motion import decode
DT=0.02
def run(rows,near=None,old=False,CARRY=25.0,QUIET_OFF=12.0,QUIET_ROLL=40.0,DWELL=0.12,OFF_DWELL=0.6,PARK=1.0,STILL=2.0,DEAD=6.0,THR=2.0,RECENTRE=20.0):
    """old=True: the 0.1.0 rule (only fast movement on the other axes resets the angle).
    New rule: the angle is held at zero until the gate is open. The gate closes when the other axes
    move faster than CARRY (being carried) or the tool has been still for PARK seconds (put down, then it
    needs a carry to wake). It opens after DWELL seconds with everything quiet, or OFF_DWELL seconds with
    only the other axes quiet."""
    ang=0.0; open_=False; quiet=offq=still=0.0; parked=False; out=[]; lo=hi=0.0; motor=False
    for i,(gx,gy,gz,btn,mot,cur) in enumerate(rows):
        if near and motor and not near[i]: ang=0.0; motor=False      # a start nobody asked for: counted by the caller, then start again
        if near and near[i] and not near[i-1]: ang=0.0
        off=max(abs(gy),abs(gz)); r=gx
        d=r*DT if abs(r)>=DEAD else 0.0
        if not motor:
            if old:
                if off>45.0: ang=0.0; d=0.0
                elif d==0.0: ang=max(0.0,abs(ang)-RECENTRE*DT)*(1 if ang>0 else -1)
            else:
                lo=min(lo,gx); hi=max(hi,gx)
                if off<1.0 and hi-lo<=STILL: still+=DT
                else: still=0.0; lo=hi=gx
                if still>=PARK: parked=True; open_=False
                if off>CARRY: open_=False; parked=False; quiet=offq=0.0
                elif not open_ and not parked:
                    offq = offq+DT if off<QUIET_OFF else 0.0
                    quiet = quiet+DT if (off<QUIET_OFF and abs(r)<QUIET_ROLL) else 0.0
                    if quiet>=DWELL-1e-9 or offq>=OFF_DWELL-1e-9: open_=True
                if not open_: ang=0.0; d=0.0
                elif d==0.0: ang=max(0.0,abs(ang)-RECENTRE*DT)*(1 if ang>0 else -1)
        ang=max(-80.0,min(80.0,ang+d)); motor=abs(ang)>THR
        out.append((motor,open_,parked,ang))
    return out
if __name__=='__main__':
    h,rows=decode(open(sys.argv[1],'rb').read())
    def segs(flags):
        s=[];a=None
        for i,f in enumerate(flags+[False]):
            if f and a is None: a=i
            if not f and a is not None: s.append((a,i)); a=None
        return s
    # "wanted" = within 0.3 s of the run button being held (the user only presses for intended twists)
    held=[r[3] for r in rows]; near=[any(held[max(0,i-15):i+15]) for i in range(len(rows))]
    def bursts(idx):
        g=[]
        for i in idx:
            if g and i-g[-1][-1]<=10: g[-1].append(i)
            else: g.append([i])
        return g
    for name,kw in (('0.1.0 Smooth',dict(old=True)),('new',dict())):
        o=run(rows,near,**kw); m=[x[0] for x in o]
        bad=bursts([i for i in range(1,len(rows)) if m[i] and not near[i]])
        print('%-13s starts with the button released: %d  at %s'%(name,len(bad),[round(g[0]*DT,1) for g in bad]))
        for a,b in segs([bool(r[4]) for r in rows]):
            w=[i for i in range(a-15,b) if m[i]]
            print('   real motor start %5.2f s -> model %s'%(a*DT,'%+.2f s'%((w[0]-a)*DT) if w else 'NEVER'))
        pk=segs([x[2] for x in o]); print('   judged "put down":',[(round(a*DT,1),round(b*DT,1)) for a,b in pk])
