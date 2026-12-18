"""Runs pieces of the patched ES15S firmware in Unicorn and renders the OLED framebuffer."""
import struct, sys, os
from unicorn import *
from unicorn.arm_const import *
HERE=os.path.dirname(os.path.abspath(__file__))+'/..'
BASE=0x08008000; STOP=0x08000100; FB=0x20002c54; ROT=0x20003153
MENU=0x200030a8; TMR=0x20002e54; STORE=0x08018400; RUN=0x20002ec8; SET=0x20000000
CAVE=0x08016cac
class Emu:
    def __init__(s, image='patched.bin'):
        mu=s.mu=Uc(UC_ARCH_ARM, UC_MODE_THUMB|UC_MODE_MCLASS)
        mu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M3)
        mu.mem_map(0x08000000,0x20000); mu.mem_write(0x08000000,b'\xff'*0x20000)
        mu.mem_write(BASE,open(HERE+'/'+image,'rb').read())
        mu.mem_write(STOP,b'\xfe\xe7')
        mu.mem_write(0x0800baf6,b'\x70\x47')   # emulator only: skip the bit-banged I2C transfer of the frame to the OLED
        mu.mem_map(0x20000000,0x5000); mu.mem_map(0x40000000,0x30000); mu.mem_map(0xE0000000,0x100000)
        s.tick=0xffffff; s.resets=0; s.delay_reads=0
        mu.hook_add(UC_HOOK_MEM_READ, s._rd, begin=0xE000E018, end=0xE000E01B)
        mu.hook_add(UC_HOOK_MEM_READ, s._rd, begin=0x4002200C, end=0x4002200F)   # FLASH_SR: flags are write-1-to-clear
        mu.hook_add(UC_HOOK_MEM_WRITE, s._wr, begin=0xE000ED0C, end=0xE000ED0F)
        mu.hook_add(UC_HOOK_MEM_WRITE, s._wr, begin=0x40022010, end=0x40022013)
        s.w32(0x40011408,2)            # GPIOD: SET released (high), run released (low)
        s.w32(0x40010808,0x8000)       # GPIOA: PA15 high = on battery
        mu.reg_write(UC_ARM_REG_SP,0x20004160)
        try: mu.emu_start(0x080169b5, 0x0801414c)   # C runtime init up to main()
        except UcError as ex: print('init error',ex,hex(mu.reg_read(UC_ARM_REG_PC)),hex(mu.reg_read(UC_ARM_REG_LR))); raise
        assert mu.reg_read(UC_ARM_REG_PC)==0x0801414c, hex(mu.reg_read(UC_ARM_REG_PC))
    def _rd(s,mu,acc,addr,size,val,ud):
        if addr==0x4002200C: mu.mem_write(addr,b'\0\0\0\0'); return
        if addr==0xE000E018:
            s.tick=(s.tick-97)&0xffffff; s.delay_reads+=1; mu.mem_write(addr,struct.pack('<I',s.tick))
    def _wr(s,mu,acc,addr,size,val,ud):
        if addr==0xE000ED0C and val==0x05FA0004: s.resets+=1; mu.emu_stop()
        if addr==0x40022010 and (val&0x42)==0x42:       # FLASH_CR: page erase start
            ar=s.r32(0x40022014)&~0x3ff; mu.mem_write(ar,b'\xff'*0x400)
    def r8(s,a): return s.mu.mem_read(a,1)[0]
    def r16(s,a): return struct.unpack('<H',s.mu.mem_read(a,2))[0]
    def r32(s,a): return struct.unpack('<I',s.mu.mem_read(a,4))[0]
    def w8(s,a,v): s.mu.mem_write(a,bytes([v&255]))
    def w16(s,a,v): s.mu.mem_write(a,struct.pack('<H',v))
    def w32(s,a,v): s.mu.mem_write(a,struct.pack('<I',v))
    def call(s,addr,*args,count=20_000_000):
        mu=s.mu
        for r,v in zip((UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3),args): mu.reg_write(r,v)
        mu.reg_write(UC_ARM_REG_SP,0x20004100); mu.reg_write(UC_ARM_REG_LR,STOP|1)
        mu.emu_start(addr|1,STOP)
        pc=mu.reg_read(UC_ARM_REG_PC)
        if pc!=STOP and not s.resets: raise RuntimeError('did not return, pc=%x'%pc)
        return mu.reg_read(UC_ARM_REG_R0)
    def screen(s):
        fb=s.mu.mem_read(FB,0x200); rot=s.r8(ROT)
        def phys(row,col): return (fb[(row//8)*0x80+col]>>(row%8))&1
        W,H,f=128,32,lambda x,y: phys(31-y,127-x)   # as the user sees it (menus are upright in this frame)
        return [[f(x,y) for x in range(W)] for y in range(H)]
    def show(s,title=''):
        g=s.screen(); print('---',title,'(%dx%d)'%(len(g[0]),len(g)))
        for y in range(0,len(g),2):
            print(''.join(' ▀▄█'[g[y][x]|(g[y+1][x]<<1)] for x in range(len(g[0]))).rstrip())
