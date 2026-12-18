#!/bin/bash
# Compiles src/hooks.c + src/start.s into src/cave.bin (position-independent, no relocations).
set -e
cd "$(dirname "$0")"
L=${LLVM_BIN:-/opt/homebrew/opt/llvm/bin}   # any LLVM with ARM support: clang, llvm-objdump, llvm-objcopy
CF="--target=thumbv7m-none-eabi -mcpu=cortex-m3 -Os -ffreestanding -fno-builtin -fropi -fno-jump-tables -fno-unwind-tables -fno-asynchronous-unwind-tables"
$L/clang $CF -S src/hooks.c -o src/hooks.s
(cat src/start.s; echo '  .section .text.start,"ax",%progbits'
 grep -v -E '^\s*\.(section|text)\b|^\s*\.(globl|eabi_attribute|fpu|cpu|arch|file|ident|addrsig)' src/hooks.s) > src/all.s
$L/clang $CF -c src/all.s -o src/all.o
if $L/llvm-objdump -r -j .text.start src/all.o | grep -q R_ARM; then echo "unresolved relocations"; $L/llvm-objdump -r src/all.o; exit 1; fi
$L/llvm-objcopy -O binary -j .text.start src/all.o src/cave.bin
ls -l src/cave.bin
