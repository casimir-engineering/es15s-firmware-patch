import sys; sys.path.insert(0,__file__.rsplit('/',1)[0])
from emu import *
e=Emu()
e.call(0x0800abd8); e.call(0x0800a4e4)
e.call(0x0800a6d8); e.show('idle screen')
e.call(0x0800a5ea)                                  # run-state entry: screw start position
for cur,peak in ((0,0),(300,300),(700,1000),(1500,1500)):
    e.w32(TMR+0x20,0); e.w32(TMR+0x3c,0); e.w16(RUN+0x2c,cur); e.w16(RUN+0x2e,peak); e.w8(RUN+1,1); e.w8(RUN+0x20,1)
    e.call(0x0800a50c,RUN); e.show('run screen, gear limit %d, current=%d peak=%d'%(e.r16(0x080166f0+2*e.r8(SET+0x23)),cur,peak))
