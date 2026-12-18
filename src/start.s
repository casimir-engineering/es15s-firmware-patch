  .syntax unified
  .thumb
  .section .text.start,"ax",%progbits
  .global _start
_start:
  b.w boot_delay      @ +0
  b.w sleep_ms        @ +4   result in r0
  b.w sleep_ms_r1     @ +8   result in r1, r0 kept
  b.w hook_change     @ +12
  b.w hook_draw       @ +16
  b.w hook_keys       @ +20
  b.w hook_runflush   @ +24
  b.w hook_angle      @ +28
  b.w hook_loop       @ +32
  b.w hook_sector     @ +36
  b.w hook_idleflush  @ +40
  .thumb_func
sleep_ms_r1:
  push {r0, r2, r3, lr}
  bl sleep_ms
  mov r1, r0
  pop {r0, r2, r3, pc}
