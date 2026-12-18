import struct
"""Boots the patched firmware in the emulator through its real init, then drives the real main loop."""
import sys; sys.path.insert(0,__file__.rsplit('/',1)[0])
from emu import *
ADC=0x200030a0
class Dev(Emu):
    def __init__(s,image='patched.bin',store=None):
        super().__init__(image)
        mu=s.mu
        mu.mem_map(0x42000000,0x2000000)
        if store is not None: mu.mem_write(STORE,store)
        s.gyro=[0.0]*6; s.t=0
        s.w32(0x40021000,0x0302ff83); s.w32(0x40021004,8)
    def run(s,addr,timeout=20_000_000):
        mu=s.mu
        mu.reg_write(UC_ARM_REG_LR,STOP|1)
        try: mu.emu_start(addr|1,STOP,timeout=timeout)
        except UcError as ex: print('err',ex)
        return mu.reg_read(UC_ARM_REG_PC)
    INIT=[0x08014226,0x0800c078,0x0800d0e2,0x0800cef0,0x0800ad04,0x08009da0,(0x0800bbdc,1),
          0x0800bc6e,0x0800aeb6,0x0800abd8,0x0800a4e4,0x0800ae34,0x080142cc,0x0800a21a,(0x0800ae4e,0),
          CAVE+0,0x08014308,(0x0800ae4e,1),0x08009566,(0x0800ad0e,0),0x0800cef0]
    def boot(s,verbose=False):
        """The init list of the firmware's own start-up routine, minus clock setup, the bootloader's sensor probe and the licence check."""
        for f in s.INIT:
            f,args=(f[0],f[1:]) if isinstance(f,tuple) else (f,())
            for r,v in zip((UC_ARM_REG_R0,UC_ARM_REG_R1),args): s.mu.reg_write(r,v)
            s.mu.reg_write(UC_ARM_REG_SP,0x20004100)
            pc=s.run(f,timeout=5_000_000)
            if pc!=STOP or verbose: print('init %08x -> %s'%(f,'ok' if pc==STOP else 'STUCK at %08x'%pc))
        # fake gyro driver (the real one lives in the bootloader): bx lr at FAKE, filled in by a code hook
        FAKE=0x08000200; s.mu.mem_write(FAKE,b'\x70\x47')
        s.mu.hook_add(UC_HOOK_CODE,s._gyro,begin=FAKE,end=FAKE+1)
        for off in (0,4,8): s.w32(0x20003024+off,FAKE|1)
        s.mu.mem_write(0x20003024+0xc,struct.pack('<f',1.0)); s.w8(0x20003024+0x11,1)
        s.call(0x0800904e,1)                       # main(): start in the idle state
        s.adc(batt=s.BATT)
    def _gyro(s,mu,addr,size,ud):
        mu.mem_write(mu.reg_read(UC_ARM_REG_R0),struct.pack('<6f',*s.gyro))
    BATT=3600
    def adc(s,batt=None,cur=None):
        if batt is not None: s.w16(ADC,batt); s.w16(ADC+2,batt)
        if cur is not None: s.w16(ADC+4,cur)
    def button(s,run=None,setb=None):
        v=s.r32(0x40011408)
        if run is not None: v=(v&~1)|(1 if run else 0)
        if setb is not None: v=(v&~2)|(0 if setb else 2)
        s.w32(0x40011408,v)
    @property
    def loop_pass(s):
        """First call of the main loop, as the image has it (the patch redirects it)."""
        h,l=struct.unpack('<HH',s.mu.mem_read(0x08014194,4)); S=(h>>10)&1; i1=1-(((l>>13)&1)^S); i2=1-(((l>>11)&1)^S)
        off=(S<<24)|(i1<<23)|(i2<<22)|((h&0x3ff)<<12)|((l&0x7ff)<<1)
        return 0x08014198+(off-(1<<25) if S else off)
    def ms(s,n,steps=4):
        """Advance n milliseconds: 10 ms tick interrupt + a few main-loop passes per tick."""
        for _ in range(n//10):
            s.call(0x08013cae)
            for _ in range(steps):
                s.call(s.loop_pass); s.call(0x0800a1bc)
    def f32(s,a): return struct.unpack('<f',s.mu.mem_read(a,4))[0]
    def status(s):
        return 'state=%d runflag=%d motor=%d phase=%d angle=%+.1f'%(s.r8(0x2000020c),s.r8(0x20003150),s.r8(RUN+1),s.r32(RUN+0x24),s.f32(RUN+0x68))
