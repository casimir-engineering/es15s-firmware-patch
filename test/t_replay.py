"""Feeds a real recording (data/*.bin, gyro at 50 Hz) to the emulated tool in Click on/off mode, armed,
and compares the wrist angle the firmware computes with the Python model in tools/replay.py."""
import sys; sys.path.insert(0,__file__.rsplit('/',1)[0]); sys.path.insert(0,__file__.rsplit('/',2)[0]+'/tools')
from boot import *
from decode_motion import decode
from replay import run
h,rows=decode(open(sys.argv[1] if len(sys.argv)>1 else 'data/motion1.bin','rb').read())
d=Dev('patched.bin',store=b'\xff\x01\xff\xff'); d.boot(); d.ms(100)
d.button(run=1); d.ms(60); d.button(run=0); d.ms(60)
assert d.r8(0x2000020c)==2, d.status()
held=[r[3] for r in rows]; near=[any(held[max(0,i-15):i+15]) for i in range(len(rows))]
model=run(rows,near); fw=[]; starts=[]   # near = within 0.3 s of the run button: the only moments a start is wanted
for i,r in enumerate(rows):
    if not near[i] and abs(d.f32(RUN+0x68))>2.0: starts.append(i); d.w32(RUN+0x68,0); d.ms(10); d.w32(RUN+0x68,0)   # unwanted start: note it, put the wrist back to zero
    if near[i] and not near[i-1]: d.w32(RUN+0x68,0)
    d.gyro[0],d.gyro[1],d.gyro[2]=r[0],r[1],r[2]; d.ms(20)
    if d.r8(0x2000020c)!=2 or d.r32(RUN+0x24)==7:      # keep it armed and out of the stopped phase, as the model assumes
        d.w32(RUN+0x24,0); d.w8(0x2000315f,d.r8(0x2000315f)&~8)
    fw.append((d.f32(RUN+0x68),d.r8(0x20003180+14),d.r8(0x20003180+15),d.r8(RUN+1)))
n=len(rows)
ang=sum(1 for i in range(n) if abs(fw[i][0]-model[i][3])<4.0)
gate=sum(1 for i in range(n) if bool(fw[i][1])==bool(model[i][1]))
park=sum(1 for i in range(n) if bool(fw[i][2])==bool(model[i][2]))
print('angle within 4 deg of the model: %.1f %% of samples; gate state equal: %.1f %%; put-down state equal: %.1f %%'%(100*ang/n,100*gate/n,100*park/n))
t=lambda a,b:range(int(a/0.02),int(b/0.02))
b=[x for j,x in enumerate(starts) if j==0 or x-starts[j-1]>10]; print('unwanted starts in the firmware: %d at %s'%(len(b),[round(x*0.02,1) for x in b]))
if len(sys.argv)>1: print('PASS' if ang/n>0.85 and gate/n>0.95 else 'FAIL'); sys.exit()
# the rest is specific to the first recording this was tuned on
print('table roll 29.0-29.5 s: max |angle| in firmware %.1f deg (model %.1f)'%(max(abs(fw[i][0]) for i in t(29.0,29.5)),max(abs(model[i][3]) for i in t(29.0,29.5))))
print('lying on the table 29.5-31 s: motor ever on: %s; marked as put down by %.1f s'%(any(fw[i][3] for i in t(29.5,31)),next((i*0.02 for i in t(29.5,33) if fw[i][2]),-1)))
for a in (4.04,6.38,9.94,13.70,14.60,17.10,20.10,22.26):
    w=[i for i in t(a-0.3,a+1.5) if abs(fw[i][0])>2.0]
    print('intended start %5.2f s: firmware angle passes the 2 deg threshold at %s'%(a,'%+.2f s'%(w[0]*0.02-a) if w else 'NEVER'))
ok=ang/n>0.85 and gate/n>0.95 and max(abs(fw[i][0]) for i in t(29.0,29.5))<2.0
print('PASS' if ok else 'FAIL')
