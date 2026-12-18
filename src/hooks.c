// Extra code appended to ES15S V1.71 at 0x08016cac. Entry points are in the jump table (start.s).
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;
#define FN(ret, addr, ...) ((ret (*)(__VA_ARGS__))((addr) | 1))
#define delay_ms      FN(void, 0x0800c108u, int)
#define menu_change   FN(void, 0x0800a84eu, void)
#define menu_draw     FN(void, 0x0800aa46u, void)
#define fb_clear      FN(void, 0x0800bf30u, void)
#define fb_flush      FN(void, 0x0800bf12u, void)
#define set_rotation  FN(void, 0x0800bc90u, int)
#define draw_text     FN(void, 0x0800bf48u, int, int, const char *, int)
#define fill_rect     FN(void, 0x0800b9f0u, int, int, int, int)
#define flash_unlock  FN(void, 0x0800e136u, void)
#define flash_lock    FN(void, 0x0800e148u, void)
#define flash_erase   FN(void, 0x0800c1c8u, u32)
#define flash_prog16  FN(void, 0x0800c1a4u, u32, int)

#define MENU      ((volatile u8 *)0x200030a8u)   /* [4] = item index, [5] = item count */
#define GPIOA_IDR (*(volatile u32 *)0x40010808u)
#define GPIOD_IDR (*(volatile u32 *)0x40011408u)  /* bit0 = run button (high = down), bit1 = SET (low = down) */
#define USB_FNR   (*(volatile u32 *)0x40005C48u)  /* bit13 LCK = a USB host is talking to us */
#define AIRCR     (*(volatile u32 *)0xE000ED0Cu)
#define key_scan      FN(void, 0x0800ad1eu, void)
#define STORE     0x08018400u                    /* unused flash page: one byte, sleep choice */
#define NCHOICE   5

/* ---- motion recorder ----
   Logs to 17 flash pages that the stock firmware does not use; the pages are served as the file MOTION.BIN
   on the tool's own USB disk (see hook_sector). 16-byte header, then 4-byte records every 20 ms:
     gx, gy, gz : signed code c, rate = c * |c| / 16 deg/s (mean of all gyro readings in the 20 ms)
     flags      : bit7 run button down, bit6 motor driven, bits 0-5 motor current / 64
   A record whose first byte is 0x80 means "the previous record repeated <second byte> more times". */
#define SETTINGS  ((volatile u8 *)0x20000000u)   /* +0x20 start threshold (degrees), +0x23 torque gear */
#define LOG       0x0801B800u
#define LOG_PAGES 17
#define LOG_SIZE  (LOG_PAGES * 0x400u)
#define LOG_SECT  (LOG_SIZE / 512)
#define IWDG_KR   (*(volatile u32 *)0x40003000u)
struct rec { u8 on, n, rep, pad; u16 pos, pad2; int sum[3]; u32 t; u8 prev[4]; };
#define REC       ((volatile struct rec *)0x20003160u)   /* lowest 28 bytes of the 4 KB stack area; cleared in boot_delay */

static u32 rec_on(void) { return REC->on == 1; }

/* Click on/off mode: state of the "is this a twist on a screw?" gate (see hook_angle). Cleared in boot_delay. */
struct gate { int lo, hi; u16 quiet, offq, still; u8 open, parked; };
#define GATE      ((volatile struct gate *)0x20003180u)

static void rec_put(const u8 *b) {                 /* one 4-byte record */
  u32 a = LOG + REC->pos;
  flash_unlock();
  flash_prog16(a, b[0] | (b[1] << 8));
  flash_prog16(a + 2, b[2] | (b[3] << 8));
  flash_lock();
  REC->pos += 4;
}
static void rec_flush(void) {
  if (REC->rep) { u8 b[4] = { 0x80, REC->rep, 0, 0 }; REC->rep = 0; rec_put(b); }
}

/* Flash byte 0: sleep choice. Byte 1: 1 = run button toggles (else hold). Byte 2: 1 = stock motion (else smooth). */
static u32 choice(void) {
  u32 v = *(volatile u8 *)STORE;
  return v >= NCHOICE ? NCHOICE - 1 : v;           /* blank flash -> 5 min */
}
static u32 opt_toggle(void) { return *(volatile u8 *)(STORE + 1) == 1 && !rec_on(); }   /* recording: always hold-to-run */
static u32 opt_stock(void)  { return *(volatile u8 *)(STORE + 2) == 1; }

static void save(u32 sleep, u32 toggle, u32 stock) {
  flash_unlock();
  flash_erase(STORE);
  flash_prog16(STORE, sleep | (toggle << 8));
  flash_prog16(STORE + 2, stock | 0xFF00);
  flash_lock();
}

u32 sleep_ms(void) {
  switch (choice()) {
    case 0: return 30000;
    case 1: return 60000;
    case 2: return 120000;
    case 3: return 180000;
    default: return 300000;
  }
}

static u32 usb_present(void) {
  return !(GPIOA_IDR & 0x8000) || (USB_FNR & 0x2000);
}

void boot_delay(void) {                            /* USB re-plug pause only when charging */
  REC->on = 0;
  GATE->open = 0; GATE->parked = 0; GATE->quiet = 0; GATE->offq = 0; GATE->still = 0; GATE->lo = 0; GATE->hi = 0;
  if (!(GPIOA_IDR & 0x8000)) delay_ms(100);
}

#define STATE     (*(volatile u8 *)0x2000020cu)   /* 1 = idle screen, 2 = running */
#define RUNFLAG   (*(volatile u8 *)0x20003150u)   /* "run button is down" as the rest of the firmware sees it */
#define MS        (*(volatile u32 *)0x200030ecu)
#define FLAGS     (*(volatile u8 *)0x2000315fu)   /* zeroed at every start-up, like STAMP */
#define STAMP     (*(volatile u8 *)0x2000315eu)   /* ~seconds when the motor last ran in toggle mode */
#define F_USB 1
#define F_BTN 2
#define F_LATCH 4
#define F_WAIT_MOVE 8                             /* after an automatic stop: ignore twist until the tool is moved */
#define RUNST     ((volatile u8 *)0x20002ec8u)   /* [1] motor driven, +0x24 phase, +0x2c current, +0x2e peak, +0x68 angle, +0x6c delta */
#define TOGGLE_IDLE_S 60

/* Runs every 30 ms from the tick interrupt. */
void hook_keys(void) {
  key_scan();
  u32 f = FLAGS, pins = GPIOD_IDR;
  /* USB appearing while SET is held -> reboot, so the bootloader sees SET down and opens the update disk. */
  u32 usb = usb_present();
  if (usb && !(f & F_USB) && !(pins & 2)) { AIRCR = 0x05FA0004; for (;;) {} }
  f = usb ? f | F_USB : f & ~F_USB;
  /* Toggle mode: one click starts "armed", the next click stops. */
  u32 btn = pins & 1, st = STATE;
  if (opt_toggle() && (st == 1 || st == 2)) {
    u32 now = (MS >> 10) & 0xff;
    if (btn && !(f & F_BTN)) { f ^= F_LATCH; f &= ~F_WAIT_MOVE; STAMP = now; GATE->open = 0; GATE->parked = 0; GATE->quiet = 0; GATE->offq = 0; GATE->still = 0; }
    if (f & F_LATCH) {
      if (RUNST[1]) STAMP = now;
      else if (((now - STAMP) & 0xff) >= TOGGLE_IDLE_S) f &= ~F_LATCH;
    }
    u32 run = (f & F_LATCH) != 0;
    /* Stopped by the torque limit: restart the run state once, then wait for the tool to be moved. */
    if (run && st == 2 && *(volatile u32 *)(RUNST + 0x24) == 7) { run = 0; f |= F_WAIT_MOVE; }
    RUNFLAG = run;
  } else {
    f &= ~(F_LATCH | F_WAIT_MOVE);
  }
  f = btn ? f | F_BTN : f & ~F_BTN;
  FLAGS = f;
}

/* ---- wrist angle (replaces the stock routine unless "Motion: Stock" and hold mode) ---- */
#define stock_angle   FN(void, 0x0800919au, void *)
#define get_ms        FN(u32,  0x0800ae9eu, void)
#define elapsed       FN(u32,  0x0800aea4u, u32, u32)
#define fadd          FN(u32,  0x08008900u, u32, u32)
#define fmul          FN(u32,  0x0800822cu, u32, u32)
#define u2f           FN(u32,  0x08008190u, u32)
#define i2f           FN(u32,  0x08008588u, int)
#define f2i           FN(int,  0x0800855cu, u32)
#define T_NOW     (*(volatile u32 *)0x200030f4u)
#define T_LAST    (*(volatile u32 *)0x200030f8u)
#define T_DT      (*(volatile u32 *)0x200030fcu)
#define RAW_OUT   (*(volatile u32 *)0x200030e8u)
#define GYRO_BIAS (*(volatile u32 *)0x20003068u)
#define DRV       ((volatile u8 *)0x20003024u)   /* +8 read fn, +0xc scale (float), +0x11 axis */
#define F_1000  0x447a0000u
#define F_0_001 0x3a83126fu
#define F_80    0x42a00000u
#define RATE_DEADBAND 6000      /* mdeg/s: slower roll than this is ignored (stock ignores about 17 deg/s) */
#define CARRY       25000   /* mdeg/s on the other two axes: being carried */
#define QUIET_OFF   12000
#define QUIET_ROLL  40000
#define DWELL       120     /* ms */
#define OFF_DWELL   600
#define PARK        1000
#define STILL_OFF   1000
#define STILL_RANGE 2000
#define RECENTRE      20        /* deg/s: how fast a small leftover angle fades while the motor is stopped (toggle mode) */

static int iabs(int v) { return v < 0 ? -v : v; }
static int milli(u32 f) { return f2i(fmul(f, F_1000)); }

void hook_angle(volatile u8 *run) {
  u32 toggle = opt_toggle();
  if (!toggle && opt_stock()) { stock_angle((void *)run); return; }
  u32 now = get_ms();
  T_NOW = now;
  u32 dt = elapsed(T_LAST, now);
  T_DT = dt; T_LAST = now;
  u32 raw[6];
  for (int i = 0; i < 6; i++) raw[i] = 0;
  (*(void (**)(u32 *))(DRV + 8))(raw);
  u32 ax = DRV[0x11];
  ax = ax == 1 ? 0 : ax == 3 ? 2 : 1;
  u32 r = raw[ax];
  RAW_OUT = r;
  if (milli(r) <= 2000) r = fadd(r, GYRO_BIAS);    /* same bias rule as stock */
  r = fmul(r, *(volatile u32 *)(DRV + 0xc));
  /* The clock only moves every 10 ms, and stock uses just the one gyro sample read on that pass.
     Here every pass in between is added up (in 1/16 deg/s, packed sum:24 | count:8 in the spare
     field at +0x6c, zeroed when the run state starts) and the mean is used. */
  int acc = *(volatile int *)(run + 0x6c);
  int sum = (acc >> 8) + milli(r) * 2 / 125;
  u32 n = (acc & 0xff) + 1;
  u32 delta = 0, timed = 0;
  int mean = 0;
  if (dt || n >= 255) {
    int rate = sum / (int)n * 125 / 2;             /* mean, mdeg/s */
    mean = rate; timed = dt != 0;
    if (iabs(rate) >= RATE_DEADBAND) delta = fmul(i2f(rate / 1000 * (int)dt + rate % 1000 * (int)dt / 1000), F_0_001);
    acc = 0;
  } else {
    acc = (int)((u32)sum << 8) | (int)n;
  }
  *(volatile int *)(run + 0x6c) = acc;
  u32 angle = *(volatile u32 *)(run + 0x68);
  if (toggle && !run[1]) {
    /* Motor idle in Click on/off mode. The angle is held at zero until the gate is open, so only a twist
       that starts from a tool held steady (on a screw) can start the motor. Tuned on a recording of real use:
       - closes when the other two axes move faster than CARRY (the tool is being carried or put down);
       - opens after DWELL ms with all axes quiet, or OFF_DWELL ms with the other two axes quiet;
       - after PARK ms of complete stillness the tool counts as put down, and stays closed until it is
         carried again (a tool rolling on a table turns only about its own axis, exactly like a twist). */
    u32 sc = *(volatile u32 *)(DRV + 0xc);
    int o1 = iabs(milli(fmul(raw[ax == 0 ? 1 : 0], sc))), o2 = iabs(milli(fmul(raw[ax == 2 ? 1 : 2], sc)));
    int off = o1 > o2 ? o1 : o2;
    volatile struct gate *g = GATE;
    u8 f = FLAGS;
    if (timed) {
      if (mean < g->lo) g->lo = mean;
      if (mean > g->hi) g->hi = mean;
      if (off < STILL_OFF && g->hi - g->lo <= STILL_RANGE) { if (g->still < 60000) g->still += dt; }
      else { g->still = 0; g->lo = g->hi = mean; }
      if (g->still >= PARK) { g->parked = 1; g->open = 0; }
    }
    if (off > CARRY) {
      g->open = 0; g->parked = 0; g->quiet = 0; g->offq = 0;
      if (f & F_WAIT_MOVE) FLAGS = f & ~F_WAIT_MOVE;   /* single-bit clear; the tick only sets this bit while stopped */
    } else if (timed && !g->open && !g->parked) {
      g->offq  = off < QUIET_OFF ? g->offq + dt : 0;
      g->quiet = off < QUIET_OFF && iabs(mean) < QUIET_ROLL ? g->quiet + dt : 0;
      if (g->quiet >= DWELL || g->offq >= OFF_DWELL) g->open = 1;
    }
    if (!g->open || (FLAGS & F_WAIT_MOVE)) {
      angle = 0; delta = 0;
    } else if (!delta && timed) {                  /* at rest: let a small leftover angle fade */
      int a = milli(angle), step = RECENTRE * (int)dt;
      a = a > step ? a - step : a < -step ? a + step : 0;
      angle = fmul(i2f(a), F_0_001);
    }
  }
  angle = fadd(angle, delta);
  int am = milli(angle);
  if (am > 80000) angle = F_80; else if (am < -80000) angle = F_80 | 0x80000000u;
  *(volatile u32 *)(run + 0x68) = angle;
}

/* ---- motion recorder: sampling (every main-loop pass) and the USB disk file ---- */
#define main_pass     FN(void, 0x0800aeb6u, void)
#define sector_fill   FN(void, 0x0800cb20u, u8 *, u32)
#define copy          FN(void, 0x0800d600u, void *, const void *, u32)

static void rec_start(void) {
  flash_unlock();
  for (u32 i = 0; i < LOG_PAGES; i++) { IWDG_KR = 0xAAAA; flash_erase(LOG + i * 0x400); }
  u32 sc = *(volatile u32 *)(DRV + 0xc), bias = GYRO_BIAS;
  u16 h[8] = { 0x5345, 0x314C,                     /* "ESL1" */
               sc, sc >> 16, bias, bias >> 16,
               DRV[0x11] | (SETTINGS[0x20] << 8),  /* twist axis, start threshold in degrees */
               *(volatile u8 *)STORE | (*(volatile u8 *)(STORE + 2) << 8) };
  for (u32 i = 0; i < 8; i++) flash_prog16(LOG + i * 2, h[i]);
  flash_lock();
  (*(void (**)(void))DRV)();                       /* wake the gyro, as the run state does */
  REC->n = 0; REC->rep = 0; REC->pos = 16; REC->t = MS; REC->prev[0] = 0x80;
  REC->sum[0] = REC->sum[1] = REC->sum[2] = 0;
  REC->on = 1;
}

static void rec_sample(void) {
  if (usb_present()) { rec_flush(); REC->on = 0; return; }   /* plugged in: the computer may write to the disk, which also uses the flash */
  u32 raw[6];
  for (int i = 0; i < 6; i++) raw[i] = 0;
  (*(void (**)(u32 *))(DRV + 8))(raw);
  u32 sc = *(volatile u32 *)(DRV + 0xc);
  for (int i = 0; i < 3; i++) REC->sum[i] += milli(fmul(raw[i], sc)) * 2 / 125;   /* 1/16 deg/s */
  u32 n = ++REC->n, now = MS;
  if (now - REC->t < 20 && n < 200) return;
  REC->t = now; REC->n = 0;
  u8 b[4]; u32 same = REC->rep < 255;
  for (int i = 0; i < 3; i++) {
    int v = REC->sum[i] / (int)n, m = iabs(v), c = 0;
    REC->sum[i] = 0;
    while (c < 127 && c * c + c < m) c++;          /* nearest square root */
    if (v < 0) c = -c;
    b[i] = (u8)c;
    if (REC->prev[i] != (u8)c) same = 0;
  }
  u32 cur = *(volatile u16 *)(RUNST + 0x2c) >> 6;
  b[3] = ((GPIOD_IDR & 1) << 7) | (STATE == 2 && RUNST[1] ? 0x40 : 0) | (cur > 63 ? 63 : cur);
  if (REC->prev[0] == 0x80 || b[3] != REC->prev[3]) same = 0;
  if (same) { REC->rep++; return; }
  rec_flush();
  rec_put(b);
  for (int i = 0; i < 4; i++) REC->prev[i] = b[i];
  if (REC->pos + 8 > LOG_SIZE) REC->on = 0;        /* full */
}

void hook_loop(void) {
  if (rec_on()) rec_sample();
  main_pass();
}

/* The tool's USB disk: 80 sectors, FAT12, one sector per cluster, data from sector 64 (cluster 2).
   The log is added as clusters 18.. = sectors 80.., in a file that is always there. */
#define LOG_CLUS 18
void hook_sector(u8 *buf, u32 off) {
  if (off >= 0xA000 && off < 0xA000 + LOG_SIZE) { copy(buf, (const void *)(LOG + off - 0xA000), 512); return; }
  sector_fill(buf, off);
  if (off == 0) {
    buf[19] = 80 + LOG_SECT;                       /* total sectors */
  } else if (off == 0x1000 || off == 0x2800) {     /* both FAT copies: chain the log clusters */
    for (u32 c = LOG_CLUS; c < LOG_CLUS + LOG_SECT; c++) {
      u32 v = c == LOG_CLUS + LOG_SECT - 1 ? 0xFFF : c + 1, o = c * 3 / 2;
      if (c & 1) { buf[o] = (buf[o] & 0x0F) | (v << 4); buf[o + 1] = v >> 4; }
      else       { buf[o] = v; buf[o + 1] = (buf[o + 1] & 0xF0) | (v >> 8); }
    }
  } else if (off == 0x4000) {                      /* root directory: MOTION.BIN, reusing its entry if the computer wrote one back */
    static const u8 ent[32] = { 'M','O','T','I','O','N',' ',' ','B','I','N', 0x21, 0,0,0,0, 0x92,0x5D,0x92,0x5D, 0,0, 0,0,0x92,0x5D,
                                LOG_CLUS, 0, LOG_SIZE & 0xFF, (LOG_SIZE >> 8) & 0xFF, 0, 0 };
    u8 *e = 0;
    for (u32 i = 0; i < 16; i++) {
      u8 *p = buf + i * 32; u32 k = 0;
      while (k < 11 && p[k] == ent[k]) k++;
      if (k == 11) { e = p; break; }
      if (!e && (p[0] == 0 || p[0] == 0xE5)) e = p;
    }
    if (e) copy(e, ent, 32);
  }
}

#define ITEM_SLEEP  12
#define ITEM_BUTTON 13
#define ITEM_MOTION 14
#define ITEM_RECORD 15

void hook_change(void) {
  u32 it = MENU[4];
  if (it < ITEM_SLEEP) { menu_change(); return; }
  if (it == ITEM_RECORD) {
    if (rec_on()) { rec_flush(); REC->on = 0; } else rec_start();
    return;
  }
  u32 sl = choice(), tg = *(volatile u8 *)(STORE + 1) == 1, sk = opt_stock();
  if (it == ITEM_SLEEP) { if (++sl >= NCHOICE) sl = 0; }
  else if (it == ITEM_BUTTON) tg ^= 1;
  else sk ^= 1;
  save(sl, tg, sk);
}

static void put(char *d, const char *s) { while ((*d++ = *s++)) {} }

void hook_draw(void) {
  u32 it = MENU[4];
  if (it < ITEM_SLEEP) { menu_draw(); return; }
  char lab[24], val[24];
  if (it == ITEM_SLEEP) {
    u32 c = choice();
    put(lab, "Sleep after");
    put(val, c == 0 ? "30 sec" : c == 1 ? "1 min" : c == 2 ? "2 min" : c == 3 ? "3 min" : "5 min");
  } else if (it == ITEM_BUTTON) {
    put(lab, "Run button");
    put(val, *(volatile u8 *)(STORE + 1) == 1 ? "Click on/off" : "Hold");
  } else if (it == ITEM_RECORD) {
    put(lab, "Record motion");
    put(val, rec_on() ? "Recording" : *(volatile u16 *)(LOG + 16) != 0xFFFF ? "Saved. Click: new" : "Click to start");
  } else {
    put(lab, "Motion");
    put(val, opt_stock() ? "Stock" : "Smooth");
  }
  fb_clear();
  set_rotation(2);
  draw_text(0, 4, lab, 0);
  draw_text(0, 20, val, 0);
  fill_rect((it - 1) * 128 / (MENU[5] - 1), 28, 12, 4);
  fb_flush();
}

/* Run screen: torque bar at the free end of the display (left of the moving screw).
   Height = motor current relative to the selected torque gear's limit; the tick is the peak of this run.
   The run screen uses rotation 3: (x, y) here = (row from the top, column from the right) as the user sees it. */
#define LIMITS    ((const u16 *)0x080166f0u)     /* current limit per torque gear */
#define BAR_Y     115
#define BAR_W     12
#define BAR_H     28

static u32 bar_px(u32 cur, u32 lim) {
  u32 h = cur * BAR_H / lim;
  return h > BAR_H ? BAR_H : h;
}

/* While recording: a line along the bottom edge that grows as the memory fills, on the idle and run screens. */
static void rec_line(void) {
  if (rec_on()) fill_rect(31, 0, 1, 2 + REC->pos * 126 / LOG_SIZE);
}

void hook_idleflush(void) { rec_line(); fb_flush(); }

void hook_runflush(void) {
  u32 gear = SETTINGS[0x23];
  u32 lim = LIMITS[gear > 5 ? 5 : gear];
  u32 h  = bar_px(*(volatile u16 *)(RUNST + 0x2c), lim);
  u32 hp = bar_px(*(volatile u16 *)(RUNST + 0x2e), lim);
  fill_rect(0, BAR_Y, 32, 1);                    /* frame */
  fill_rect(0, BAR_Y + BAR_W - 1, 32, 1);
  fill_rect(0, BAR_Y, 1, BAR_W);
  fill_rect(31, BAR_Y, 1, BAR_W);
  if (h)  fill_rect(30 - h, BAR_Y + 2, h, BAR_W - 4);
  if (hp > h) fill_rect(30 - hp, BAR_Y + 2, 1, BAR_W - 4);
  rec_line();
  fb_flush();
}
