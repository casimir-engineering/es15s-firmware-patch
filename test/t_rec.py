"""Motion recorder: record a scripted movement through the real menu, read MOTION.BIN back through the
tool's USB-disk sector code, mount that disk image with macOS, decode, compare with what was fed in."""
import sys, os, subprocess, tempfile; sys.path.insert(0,__file__.rsplit('/',1)[0]); sys.path.insert(0,__file__.rsplit('/',2)[0]+'/tools')
from boot import *
from decode_motion import decode
ok=True
def check(name,cond,info=''):
    global ok; ok&=bool(cond); print(('PASS ' if cond else 'FAIL ')+name,info)
def click(d,run=True):
    (d.button(run=1) if run else d.button(setb=1)); d.ms(60 if run else 150); (d.button(run=0) if run else d.button(setb=0)); d.ms(60)
st=lambda d:d.r8(0x2000020c)
REC=0x20003160; LOG=0x0801B800
d=Dev('patched.bin',store=b'\xff\x01\xff\xff'); d.boot(); d.ms(100)     # saved setting: Click on/off
d.w8(REC,1); d.call(CAVE+0); check('recording is off after start-up',d.r8(REC)==0)
d.button(setb=1); d.ms(900); d.button(setb=0); d.ms(100)
while d.r8(MENU+4)!=15: click(d,run=False)
d.show('menu: item 15'); click(d); d.ms(50); d.show('after click')
check('click starts recording, header written',d.r8(REC)==1 and bytes(d.mu.mem_read(LOG,4))==b'ESL1')
d.button(setb=1); d.ms(900); d.button(setb=0); d.ms(200); check('back on the idle screen',st(d)==1,d.status())
script=[]   # (gx,gy,gz,button,ms)
def seg(g,btn,ms):
    d.gyro[0],d.gyro[1],d.gyro[2]=g; d.button(run=btn); d.ms(ms); script.append((g,btn,ms))
t0=d.r16(REC+4)
seg((0.4,-0.3,0.2),0,1000)            # lying on the table
seg((35.0,60.0,-20.0),0,600)          # picked up
seg((0.0,0.0,0.0),1,200)              # button down
seg((120.0,3.0,-2.0),1,400)           # twist
seg((-120.0,0.0,0.0),1,400)           # back
seg((0.0,0.0,0.0),0,300)
d.show('idle screen while recording')
check('recording: a click does not latch (hold-to-run while recording)',d.r8(0x20003150)==0 and st(d)==1,d.status())
# stop from the menu
d.button(setb=1); d.ms(900); d.button(setb=0); d.ms(100)
while d.r8(MENU+4)!=15: click(d,run=False)
click(d); d.ms(50); d.show('menu after stop'); check('second click stops',d.r8(REC)==0)
# read the whole disk through the firmware's sector routine
img=bytearray()
for sec in range(80+34):
    d.call(CAVE+36,0x20004800,sec*512); img+=d.mu.mem_read(0x20004800,512)
tmp=tempfile.mkdtemp(); p=tmp+'/disk.img'; open(p,'wb').write(img)
out=subprocess.run(['hdiutil','attach','-readonly','-nobrowse',p],capture_output=True,text=True)
mnt=out.stdout.strip().split('\t')[-1].strip() if out.returncode==0 else ''
check('macOS mounts the disk',bool(mnt) and os.path.isdir(mnt),out.stdout.strip()+out.stderr.strip())
data=open(mnt+'/MOTION.BIN','rb').read() if mnt else b''
if mnt: print('  files:',os.listdir(mnt)); subprocess.run(['hdiutil','detach',mnt],capture_output=True)
check('MOTION.BIN is %d bytes'%(34*512),len(data)==34*512,len(data))
hdr,rows=decode(data); print('  header',hdr,'| samples',len(rows),'| bytes used',d.r16(REC+4))
tot=sum(s[2] for s in script)+ (900+100)  # plus the menu long-press time before stop
check('sample count matches the time recorded',abs(len(rows)*20-tot)<=1500,(len(rows)*20,tot))
# find each scripted segment in the decoded data by its middle
def mean(rs,k): return sum(r[k] for r in rs)/max(1,len(rs))
twist=[r for r in rows if r[3]==1 and r[0]>60]; back=[r for r in rows if r[3]==1 and r[0]<-60]; carry=[r for r in rows if r[3]==0 and r[1]>30]
check('twist while held: about 400 ms at +120 deg/s',15<=len(twist)<=22 and abs(mean(twist,0)-120)<8,(len(twist),round(mean(twist,0),1)))
check('untwist: about 400 ms at -120 deg/s',15<=len(back)<=22 and abs(mean(back,0)+120)<8,(len(back),round(mean(back,0),1)))
check('carrying without the button: 60 and -20 deg/s on the other axes',25<=len(carry)<=32 and abs(mean(carry,1)-60)<5 and abs(mean(carry,2)+20)<3,(len(carry),round(mean(carry,1),1),round(mean(carry,2),1)))
i0=rows.index(carry[0]); rest=rows[i0-40:i0-5]; check('at rest: small values kept (0.4, -0.3, 0.2 deg/s)',all(abs(mean(rest,k)-v)<0.2 for k,v in ((0,0.4),(1,-0.3),(2,0.2))),[round(mean(rest,k),2) for k in range(3)])
check('motor flag set during the twist',sum(r[4] for r in twist)>5,sum(r[4] for r in twist))
# the same with the firmware's own settings file on the disk
d3=Dev('patched.bin'); d3.boot(); d3.ms(50)
import struct
d3.mu.mem_write(0x20000218,bytes.fromhex('f8ffffff0f')); d3.mu.mem_write(0x20000418,bytes.fromhex('f8ffffff0f'))
d3.mu.mem_write(0x20000618,b'CONFIG  TXT'+bytes([0x20])+bytes(14)+struct.pack('<HI',2,9)); d3.mu.mem_write(0x08019600,b'Speed=2\r\n')
img=bytearray()
for sec in range(80+34): d3.call(CAVE+36,0x20004800,sec*512); img+=d3.mu.mem_read(0x20004800,512)
p=tmp+'/disk2.img'; open(p,'wb').write(img)
out=subprocess.run(['hdiutil','attach','-readonly','-nobrowse',p],capture_output=True,text=True)
mnt=out.stdout.strip().split('\t')[-1].strip() if out.returncode==0 else ''
names=sorted(os.listdir(mnt)) if mnt else []
cfg=open(mnt+'/CONFIG.TXT','rb').read() if 'CONFIG.TXT' in names else b''
if mnt: subprocess.run(['hdiutil','detach',mnt],capture_output=True)
check('disk with the settings file: both files listed, settings file readable',names==['CONFIG.TXT','MOTION.BIN'] and b'=' in cfg,(names,cfg[:40]))
chk=subprocess.run(['fsck_msdos','-n',p],capture_output=True,text=True) if False else None
# full memory stops by itself
d2=Dev('patched.bin'); d2.boot(); d2.ms(100); d2.w8(MENU+4,15); d2.call(CAVE+12)
import random; random.seed(1); n=0
while d2.r8(REC)==1 and n<6000:
    d2.gyro[0]=random.uniform(-300,300); d2.gyro[1]=random.uniform(-50,50); d2.ms(20,steps=2); n+=1
check('stops by itself when the memory is full',d2.r8(REC)==0 and d2.r16(REC+4)<=34*512,'after %.0f s, %d bytes'%(n*0.02,d2.r16(REC+4)))
check('settings page untouched by recording',bytes(d2.mu.mem_read(STORE,4))==b'\xff\xff\xff\xff')
d2.call(CAVE+12); d2.ms(100); on=d2.r8(REC); d2.w32(0x40010808,0); d2.ms(50); check('plugging in USB ends the recording',on==1 and d2.r8(REC)==0)
print('ALL PASS' if ok else 'SOME FAILED')
