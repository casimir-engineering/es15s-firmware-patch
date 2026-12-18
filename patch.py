#!/usr/bin/env python3
"""Patches Miniware's ES15S firmware V1.71 (ES15SAPPV171.hex) and writes ES15SFW.HEX.

usage: python3 patch.py [path/to/ES15SAPPV171.hex]      (default: stock/ES15SAPPV171/ES15SAPPV171.hex)

The added code is src/cave.bin, built from src/hooks.c by ./build_cave.sh (a prebuilt copy is in the repo).
It is appended after the stock image and reached through the few call sites patched below.
Settings added by the patch live in one flash page at 0x08018400."""
import struct, os, sys, hashlib
from intelhex import IntelHex
HERE=os.path.dirname(os.path.abspath(__file__))
SRC=sys.argv[1] if len(sys.argv)>1 else HERE+'/stock/ES15SAPPV171/ES15SAPPV171.hex'; OUT=HERE+'/ES15SFW.HEX'
STOCK_SHA256='f40cbb48682b27aeb43aad0d41aa8d87abd9e088ad7da3236f240693f8963ed5'
if not os.path.exists(SRC): sys.exit('Stock firmware not found at %s - download ES15SAPPV171.zip from Miniware (see README) and unzip it there.'%SRC)
if hashlib.sha256(open(SRC,'rb').read()).hexdigest()!=STOCK_SHA256: sys.exit('%s is not the V1.71 file this patch was made for (SHA-256 differs).'%SRC)
BASE=0x08008000; CAVE=0x08016cac
ih=IntelHex(SRC)
IntelHex(SRC).tobinfile(HERE+'/app.bin',start=0x08008000,size=0x08016cac-0x08008000)   # stock image, for the emulator tests
assert max(ih.addresses())==CAVE-1
def rd(a,n): return bytes(ih[a+i] for i in range(n))
def wr(a,b,expect=None):
    if expect is not None: assert rd(a,len(expect)//2)==bytes.fromhex(expect),(hex(a),rd(a,len(expect)//2).hex())
    for i,x in enumerate(b): ih[a+i]=x
def bl(src,dst):
    off=dst-(src+4); assert -(1<<24)<=off<(1<<24)
    s=(off>>24)&1; i1=(off>>23)&1; i2=(off>>22)&1
    j1=(~(i1^s))&1; j2=(~(i2^s))&1
    return struct.pack('<HH',0xF000|(s<<10)|((off>>12)&0x3ff),0xD000|(j1<<13)|(j2<<11)|((off>>1)&0x7ff))
cave=open(HERE+'/src/cave.bin','rb').read()
cave+=b'\x00'*(-len(cave)%4)
assert CAVE+len(cave)<=0x08018000
wr(CAVE,cave)
BOOT_DELAY,SLEEP_R0,SLEEP_R1,HOOK_CHANGE,HOOK_DRAW,HOOK_KEYS,HOOK_RUNFLUSH,HOOK_ANGLE,HOOK_LOOP,HOOK_SECTOR,HOOK_IDLEFLUSH=(CAVE+4*i for i in range(11))
NOP=bytes.fromhex('00bf')
wr(0x08014202,bl(0x08014202,BOOT_DELAY)+NOP,'6420f7f780ff')   # movs r0,#100; bl delay_ms
wr(0x08009ac4,bl(0x08009ac4,SLEEP_R0),'42f21070')             # idle state entry: movw r0,#10000
wr(0x08009ae2,bl(0x08009ae2,SLEEP_R1),'42f21071')             # idle state activity: movw r1,#10000
wr(0x0800ae46,bl(0x0800ae46,SLEEP_R0),'42f21070')             # timers init: movw r0,#10000
wr(0x0800a4f6,bytes.fromhex('1020'),'0c20')                   # menu item count 12 -> 16
wr(0x08009e4c,bl(0x08009e4c,HOOK_CHANGE),'00f0fffc')          # menu: run-button click (bl 0x800a84e)
wr(0x08009e88,bl(0x08009e88,HOOK_DRAW),'00f0ddfd')            # menu: draw (bl 0x800aa46)
wr(0x08013cbe,bl(0x08013cbe,HOOK_KEYS),'f7f72ef8')             # tick: button scan (bl 0x800ad1e)
wr(0x0800a5e0,bl(0x0800a5e0,HOOK_RUNFLUSH),'01f097fc')         # run screen: flush (bl 0x800bf12)
wr(0x08009292,bl(0x08009292,HOOK_ANGLE),'fff782ff')            # motion control: wrist angle (bl 0x800919a)
wr(0x08014194,bl(0x08014194,HOOK_LOOP),None)                   # main loop pass (bl 0x800aeb6): motion recorder
wr(0x0800ccbe,bl(0x0800ccbe,HOOK_SECTOR),None)                 # USB disk: fill one sector (bl 0x800cb20)
wr(0x0800a7a6,bl(0x0800a7a6,HOOK_IDLEFLUSH),None)              # idle screen: flush (bl 0x800bf12)
END=CAVE+len(cave)
ih.tobinfile(HERE+'/patched.bin',start=BASE,size=END-BASE)
# write the hex in the stock file's exact layout (CRLF, record order), patching records in place
def rec(addr,typ,data):
    b=bytes([len(data),addr>>8,addr&255,typ])+data
    return ':'+(b+bytes([(-sum(b))&255])).hex().upper()
out=[];base=0
for l in open(SRC,'rb').read().decode('ascii').split('\r\n'):
    if not l: continue
    n=int(l[1:3],16);a=int(l[3:7],16);t=int(l[7:9],16);data=bytes.fromhex(l[9:9+2*n])
    if t==4: base=int.from_bytes(data,'big')<<16
    if t!=0: out.append(l); continue
    full=base+a
    if full+n==CAVE:                       # last stock record: continue with the appended code
        x=full
        while x<END:
            k=min(16,END-x); out.append(rec(x&0xffff,0,rd(x,k))); x+=k
    else:
        nd=rd(full,n); out.append(l if nd==data else rec(a,0,nd))
open(OUT,'wb').write(('\r\n'.join(out)+'\r\n').encode())
chk=IntelHex(OUT); pb=open(HERE+'/patched.bin','rb').read()
assert all(chk[x]==pb[x-BASE] for s,e in chk.segments() for x in range(s,e)) and chk.segments()[-1][1]==END
print('wrote',OUT,'end',hex(END))
