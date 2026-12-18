"""Scenario checks on the emulated tool. Each prints PASS/FAIL."""
import sys; sys.path.insert(0,__file__.rsplit('/',1)[0])
from boot import *
ok=True
def check(name,cond,info=''):
    global ok; ok&=bool(cond); print(('PASS ' if cond else 'FAIL ')+name,info)
def dev(store=b'\xff\xff\xff\xff',image='patched.bin'):
    d=Dev(image,store=store); d.boot(); d.ms(100); return d
def click(d,run=True,ms=None):
    ms=ms or (60 if run else 150)
    (d.button(run=1) if run else d.button(setb=1)); d.ms(ms); (d.button(run=0) if run else d.button(setb=0)); d.ms(60)
st=lambda d:d.r8(0x2000020c)
ang=lambda d:d.f32(RUN+0x68)

# --- A/B: hold mode, slow twist: smooth vs stock motion
for nm,store,img in (('smooth',b'\xff\xff\xff\xff','patched.bin'),('stock setting',b'\xff\xff\x01\xff','patched.bin'),('unpatched fw',b'\xff\xff\xff\xff','app.bin')):
    d=dev(store,img); d.button(run=1); d.ms(100); d.gyro[0]=40.0; d.ms(1000); a=ang(d)
    d.gyro[0]=0; d.ms(100); print('  slow twist 40 deg/s for 1 s, %-14s angle=%+.1f motor=%d'%(nm,a,d.r8(RUN+1)))
    if nm=='smooth': check('smooth: slow twist is followed',35<a<45)
    else: sa=a
    d.gyro[0]=300.0; d.ms(200); d.gyro[0]=0; d.ms(50); print('  + fast twist 300 deg/s for 0.2 s   angle=%+.1f motor=%d'%(ang(d),d.r8(RUN+1)))
    if nm=='smooth': check('smooth: fast twist adds on top, clamped at 80',ang(d)==80.0)
    d.button(run=0); d.ms(100); check(nm+': release returns to idle',st(d)==1)
d=dev(); d.button(run=1); d.ms(100)
for i in range(100): d.gyro[0]=4.0 if i%2 else -4.0; d.ms(10)
check('smooth: +-4 deg/s tremor ignored',ang(d)==0.0 and d.r8(RUN+1)==0,'angle=%+.2f'%ang(d))
d.gyro[0]=-250.0; d.ms(200); d.gyro[0]=0; d.ms(50)
check('smooth: reverse twist drives',ang(d)<-40 and d.r8(RUN+1)==1,'angle=%+.1f dir=%d'%(ang(d),d.r8(RUN+0x20)))

# --- C: toggle mode
d=dev(b'\xff\x01\xff\xff')
click(d); d.ms(200); check('toggle: one click arms (run state stays on)',st(d)==2 and d.r8(0x20003150)==1,d.status())
d.gyro[0]=200.0; d.ms(200); d.gyro[0]=0; d.ms(100); check('toggle: twist drives motor',d.r8(RUN+1)==1,d.status())
d.gyro[0]=-200.0; d.ms(200); d.gyro[0]=0; d.ms(100); check('toggle: untwist stops motor',d.r8(RUN+1)==0 and st(d)==2,d.status())
d.gyro[0]=20.0; d.ms(100); d.gyro[0]=0; a0=ang(d); d.ms(300); check('toggle: small leftover angle fades at rest',1<a0<2 and ang(d)==0.0,'%.1f -> %.1f'%(a0,ang(d)))
d.gyro[0]=150.0; d.gyro[1]=120.0; d.ms(300); check('toggle: carrying the tool (other axes moving) does not start it',d.r8(RUN+1)==0 and ang(d)==0.0,d.status())
d.gyro[1]=0; d.ms(300); check('toggle: a roll that follows straight on (tool rolling on a table) does not start it',d.r8(RUN+1)==0 and ang(d)==0.0,d.status())
d.gyro[0]=0; d.ms(150); d.gyro[0]=150.0; d.ms(200); d.gyro[0]=0; d.ms(50); check('toggle: held steady for a moment, then twisted: drives',d.r8(RUN+1)==1,d.status())
click(d); d.ms(100); check('toggle: second click stops and returns to idle',st(d)==1 and d.r8(0x20003150)==0 and d.r8(RUN+1)==0,d.status())
# torque-limit stop (phase 7) -> re-arm only after the tool is moved
click(d); d.ms(100); d.w32(RUN+0x24,7); d.ms(200)
check('toggle: automatic stop sets wait-for-move',d.r8(0x2000315f)&8)
check('toggle: after an automatic stop it re-arms itself',st(d)==2 and d.r32(RUN+0x24)==0,d.status())
d.gyro[0]=-200.0; d.ms(300); d.gyro[0]=0; d.ms(50); check('toggle: untwisting after the stop does not reverse the screw',d.r8(RUN+1)==0 and ang(d)==0.0,d.status())
d.gyro[2]=90.0; d.ms(100); d.gyro[2]=0; d.ms(150); d.gyro[0]=200.0; d.ms(200); d.gyro[0]=0; d.ms(50)
check('toggle: after moving to the next screw, twist drives again',d.r8(RUN+1)==1,d.status())
d.gyro[0]=-200.0; d.ms(200); d.gyro[0]=0; d.ms(200)
d.gyro[0]=2.6; d.ms(1200); d.gyro[0]=140.0; d.ms(300); d.gyro[0]=2.6; d.ms(100)
check('toggle: lying still for 1 s = put down; rolling it then does not start it',d.r8(RUN+1)==0 and ang(d)==0.0,d.status())
d.gyro[1]=60.0; d.ms(100); d.gyro[1]=0; d.gyro[0]=10.0; d.ms(150); d.gyro[0]=150.0; d.ms(200); d.gyro[0]=0; d.ms(50)
check('toggle: picked up again, held steady, twisted: drives',d.r8(RUN+1)==1,d.status())
d.gyro[0]=-150.0; d.ms(200); d.gyro[0]=0; d.ms(200)
d.w8(0x2000315e,(d.r8(0x2000315e)-58)&0xff); d.ms(3000,steps=1); check('toggle: disarms by itself after 60 s without the motor',st(d)==1 and d.r8(0x20003150)==0,d.status())
# hold mode unaffected by clicks
d=dev(); click(d); d.ms(200); check('hold: click does not latch',st(d)==1 and d.r8(0x20003150)==0,d.status())

# --- sleep timer
for b,exp in ((0,30000),(1,60000),(2,120000),(3,180000),(4,300000),(0xff,300000)):
    d=dev(bytes([b,0xff,0xff,0xff])); d.ms(50)
    check('sleep choice %d -> idle timer %d ms'%(b,exp),exp-400<=d.r32(TMR+8)<=exp,d.r32(TMR+8))
d=dev(b'\x00\xff\xff\xff'); d.w32(TMR+8,2000); d.button(run=1); d.ms(100); d.button(run=0); d.ms(200)
check('activity reloads the idle timer from the setting',29000<d.r32(TMR+8)<=30000,d.r32(TMR+8))
d.w32(TMR+8,300); d.ms(600,steps=2); check('idle timer expiry powers off',st(d)==5,d.status())

# --- menu through the real state machine
d=dev(); d.button(setb=1); d.ms(900); d.button(setb=0); d.ms(100)
check('SET long press opens the menu',st(d)==3)
order=[d.r8(MENU+4)]
for i in range(13): click(d,run=False); order.append(d.r8(MENU+4))
check('menu order includes the 3 new items then wraps',order==[0,1,3,4,5,6,7,8,9,10,11,12,13,14],order)
while d.r8(MENU+4)!=12: click(d,run=False)
d.show('menu: item 12'); click(d); d.ms(50); check('run click on Sleep after: 5 min -> 30 sec, saved',d.r8(STORE)==0,d.mu.mem_read(STORE,4).hex()); d.show('after click')
click(d,run=False); d.show('menu: item 13'); click(d); d.ms(50); check('Run button -> Click on/off, saved',d.r8(STORE+1)==1 and d.r8(STORE)==0,d.mu.mem_read(STORE,4).hex()); d.show('after click')
click(d,run=False); d.show('menu: item 14'); click(d); d.ms(50); check('Motion -> Stock, saved',d.r8(STORE+2)==1,d.mu.mem_read(STORE,4).hex()); d.show('after click')
click(d,run=False); check('next item is Record motion',d.r8(MENU+4)==15)
click(d,run=False); check('then wraps to Speed',d.r8(MENU+4)==0)
v=d.r8(SET+0x21); click(d); d.ms(50); check('stock item still changes (Speed)',d.r8(SET+0x21)!=v,'%d -> %d'%(v,d.r8(SET+0x21)))
d.button(setb=1); d.ms(900); d.button(setb=0); d.ms(200); check('SET long press leaves the menu',st(d)==1,d.status())
check('toggle did not latch from the clicks made inside the menu',d.r8(0x20003150)==0)

# --- DFU anytime
d=dev(); d.button(setb=1); d.ms(300); r0=d.resets; d.w32(0x40010808,0); d.ms(60); check('SET held + USB power appears -> reboot (to bootloader)',d.resets==1 and r0==0)
d=dev(); d.button(setb=1); d.ms(300); d.w32(0x40005C48,0x2000); d.ms(60); check('SET held + USB host appears (battery full) -> reboot',d.resets==1)
d=dev(); d.w32(0x40010808,0); d.ms(500); d.button(setb=1); d.ms(900); check('USB already in, SET pressed later -> no reboot',d.resets==0,d.status())
d=dev(); d.w32(0x40010808,0); d.ms(300); check('USB plugged without SET -> no reboot',d.resets==0)
print('ALL PASS' if ok else 'SOME FAILED')
