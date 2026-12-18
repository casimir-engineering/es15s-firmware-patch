# ES15S firmware patch

An unofficial patch for the **Miniware ES15S** motion-control electric screwdriver, applied on top of
Miniware's own firmware **V1.71**.

The stock tool switches itself fully off after 10 seconds, so almost every screw starts with a cold
boot: you press, nothing happens for a moment, and the wrist turn you already made is lost. This patch
keeps the tool on for as long as you choose and adds a few things the stock firmware lacks.

> **Status: early.** The patched firmware has been flashed on one ES15S. Everything listed below passes
> in an emulator that boots the real firmware (see [Testing](#testing)), but only the sleep time has
> been used on a real tool so far. Read [Risks](#risks) before flashing.

This project is not affiliated with or endorsed by Miniware. It contains none of Miniware's firmware:
you download their V1.71 file yourself and the script patches your copy.

## What it changes

| | Stock V1.71 | With this patch |
|---|---|---|
| Time before the tool switches off | 10 s, fixed | 30 s, 1, 2, 3 or 5 min — new menu page **Sleep after** (default 5 min) |
| Entering update (DFU) mode | Only from off: wait for it to sleep, then hold SET and plug in USB | Also while it is on: hold SET and plug in USB |
| Run button | Hold to run | New menu page **Run button**: `Hold`, or `Click on/off` (one click arms the tool, the next one stops it) |
| Wrist-motion handling | One gyro reading every 10 ms; turns slower than about 17 °/s are ignored | New menu page **Motion**: `Smooth` averages every reading and follows turns down to 6 °/s; `Stock` is the original |
| Run screen | Moving screw | Adds a vertical torque bar (motor current against the selected torque gear's limit, with a peak mark) |
| Start-up on battery | Includes a 100 ms pause that only matters for USB | Pause skipped unless charging |

In `Click on/off` mode the tool has to tell a twist on a screw from everything else that happens while
it is armed. The rule was tuned on a recording of real use:

- a twist only counts once the tool has been held steady for about a tenth of a second, as it is when
  the bit sits in a screw;
- while the tool moves on its other two axes (carried, put down) nothing counts, and it has to be held
  steady again afterwards;
- after lying completely still for a second it is treated as put down, and stays asleep until it is
  picked up. A tool rolling on a table turns only about its own axis, which looks exactly like a twist;
- after it stops on the torque limit, it ignores the wrist turning back until the tool has been moved
  to the next screw;
- it disarms itself after 60 s without the motor running.

This uses the gyro only. The tool has no way to sense a screw before the motor turns, so a slow, clean
roll of the tool in your hand while it is armed still starts it.

The new pages come after the version page in the settings menu (long-press SET to open it,
SET to go to the next page, run button to change the value).

### Recording your wrist movement

A fourth new page, **Record motion**, stores what the gyro, the run button and the motor do, so the
motion handling can be tuned on real use instead of guesses. `tools/replay.py` replays a recording
through a model of the Click on/off rule and lists where the motor would have started.

1. Open the menu, go to **Record motion** and click the run button. It shows `Recording`.
2. Leave the menu and use the tool for up to about 85 seconds. While it records, the run button is always
   hold-to-run, and a thin line along the bottom edge of the screen grows as the memory fills.
   The line disappears when the memory is full.
3. Plug the tool into a computer **without** holding SET. Its normal disk appears, now with a file
   `MOTION.BIN` next to the settings file. Copy it off.
4. `python3 tools/decode_motion.py MOTION.BIN` writes a CSV: time, the three gyro axes in °/s, button,
   motor, motor current.

Starting a new recording erases the previous one. The recording ends by itself when the memory is full,
when the tool goes to sleep, or when USB is plugged in.

**Not changed:** top speed. The 470 rpm setting already drives the motor at 100 % PWM.

## Install

You need Python 3 and a USB data cable. No compiler is needed; the added code is in the repo, prebuilt.

1. Download Miniware's ES15S firmware V1.71 from Miniware:
   <https://forum.minidso.com/forumdownload/ES15SAPPV171.zip>.
   Unzip it so that you have `stock/ES15SAPPV171/ES15SAPPV171.hex` in this folder.
2. Build the patched file:

   ```bash
   pip install intelhex
   python3 patch.py
   ```

   This writes `ES15SFW.HEX`. The script refuses any input that is not exactly the V1.71 file.
   The result should have this SHA-256:
   `8e03a76d776a500d02f54613c845fec49c7b02ff0a8733c74a2adda4036959dc`

   A ready-made file of the first build is attached to the
   [v0.1.0 release](https://github.com/casimir-engineering/es15s-firmware-patch/releases/tag/v0.1.0);
   it does not have the motion recorder described below.
3. With the screwdriver **off**, hold SET and plug it into the computer. A disk named `ES15S_DFU`
   appears.
4. Copy `ES15SFW.HEX` onto that disk. On macOS, use the terminal so no extra files are written:

   ```bash
   cp -X ES15SFW.HEX /Volumes/ES15S_DFU/
   ```

5. The disk disappears and comes back. The file is now named `ES15SFW.RDY` if the tool accepted it,
   or `ES15SFW.ERR` if it did not (in that case nothing was changed). Unplug and use.

### Going back to stock

Enter update mode the same way and copy Miniware's original `ES15SAPPV171.hex` to the disk. To get the
original motion handling back without a computer, set **Motion** to `Stock` and **Run button** to
`Hold` in the menu.

## Risks

- This is a binary patch on closed firmware, written without the source. Use it at your own risk.
- It was made for **ES15S firmware V1.71 only**. Do not use it on another model or another version.
- Updating goes through Miniware's bootloader, which the patch does not touch, so a bad app firmware
  can normally be replaced by entering update mode from off. Miniware's forum does have reports of
  failed updates with their own files, mostly from Windows 11.
- Entering update mode while the tool is on relies on the bootloader opening the update disk after a
  restart with SET held. That is not confirmed on a real tool yet. The from-off method is unaffected.
- The motion thresholds were chosen without measurements on a real tool and may need tuning.
- A longer on-time uses more battery. The screen stays lit until the tool switches off.

## How it works

`patch.py` appends about 2 kB of new code after the stock image and redirects eleven places in the
stock code to it: three where the idle timer is loaded, the start-up pause, the button scan, the menu's
change and draw calls, the idle and run screens' draw, the wrist-angle routine, the main loop and the
USB disk's sector read (the last two for the recorder). The menu's page count goes from 12 to 16. The
three new settings are stored in one otherwise unused flash page at `0x08018400`; a recording uses
17 unused pages from `0x0801B800` and is shown on the tool's USB disk as `MOTION.BIN`.

- `src/hooks.c` — all the added code, with the addresses of the stock functions and variables it uses.
- `src/start.s` — the jump table at the start of the appended block.
- `src/cave.bin` — the two above, compiled. Rebuild with `./build_cave.sh` (needs LLVM with ARM
  support; set `LLVM_BIN` if it is not in `/opt/homebrew/opt/llvm/bin`).
- `patch.py` — checks the stock file, applies the patches and writes the result in the same layout as
  Miniware's file.
- `scripts/Dump.java` — the Ghidra script used to decompile the stock image
  (ARM Cortex, little-endian, base `0x08008000`).

Some things learned about the tool along the way, for anyone who wants to go further:

- "Sleep" is a real power-off: the microcontroller releases its own power latch. Waking is a cold boot
  through the bootloader.
- The microcontroller is STM32F103-class. Run button and SET are on port D, bits 0 and 1.
- The gyro driver lives in the bootloader, not in the app firmware.
- Motor PWM has a period of 1200 counts; the three speed settings ask for 694, 1194 and 1200.

## Testing

`test/` boots the patched firmware in the [Unicorn](https://www.unicorn-engine.org) CPU emulator, with
the hardware registers as plain memory, a fake gyro, fake buttons and a fake battery, then runs the
firmware's real main loop and timer interrupt.

```bash
pip install unicorn intelhex
python3 patch.py            # also writes the raw images the tests load
python3 test/t_all.py       # 42 scenarios: hold and click modes, slow twists, carrying, sleep timer, menu, update mode
python3 test/t_rec.py       # records a scripted movement, mounts the tool's disk image, decodes MOTION.BIN (macOS)
python3 test/t_replay.py MOTION.BIN   # feeds a recording to the emulated tool and compares with tools/replay.py
python3 test/t_run.py       # draws the idle and run screens, with the torque bar, as text
```

The emulator cannot tell how the real gyro, motor or bootloader behave; it checks the logic only.

## Licence

MIT, for the code in this repository. Miniware's firmware is theirs and is not included.
