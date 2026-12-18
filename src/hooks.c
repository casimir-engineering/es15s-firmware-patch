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

/* Flash byte 0: sleep choice. Byte 1: 1 = run button toggles (else hold). Byte 2: 1 = stock motion (else smooth). */
static u32 choice(void) {
  u32 v = *(volatile u8 *)STORE;
  return v >= NCHOICE ? NCHOICE - 1 : v;           /* blank flash -> 5 min */
}
static u32 opt_toggle(void) { return *(volatile u8 *)(STORE + 1) == 1; }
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
    if (btn && !(f & F_BTN)) { f ^= F_LATCH; f &= ~F_WAIT_MOVE; STAMP = now; }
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
#define RATE_DEADBAND 6000      /* mdeg/s: slower roll than this is ignored (stock ignores roughly 50-170 deg/s) */
#define MOVE_RATE     45000     /* mdeg/s on the other two axes: the tool is being carried, not twisted on a screw */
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
  u32 delta = 0;
  if (dt || n >= 255) {
    int rate = sum / (int)n * 125 / 2;             /* mean, mdeg/s */
    if (iabs(rate) >= RATE_DEADBAND) delta = fmul(i2f(rate / 1000 * (int)dt + rate % 1000 * (int)dt / 1000), F_0_001);
    acc = 0;
  } else {
    acc = (int)((u32)sum << 8) | (int)n;
  }
  *(volatile int *)(run + 0x6c) = acc;
  u32 angle = *(volatile u32 *)(run + 0x68);
  if (toggle && !run[1]) {
    u32 sc = *(volatile u32 *)(DRV + 0xc);
    int o1 = iabs(milli(fmul(raw[ax == 0 ? 1 : 0], sc))), o2 = iabs(milli(fmul(raw[ax == 2 ? 1 : 2], sc)));
    u8 f = FLAGS;
    if (o1 > MOVE_RATE || o2 > MOVE_RATE) {        /* being carried: start again from zero */
      angle = 0; delta = 0;
      if (f & F_WAIT_MOVE) FLAGS = f & ~F_WAIT_MOVE;   /* single-bit clear; the tick only sets this bit while stopped */
    } else if (f & F_WAIT_MOVE) {
      angle = 0; delta = 0;
    } else if (!delta && dt) {                     /* at rest: let a small leftover angle fade */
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

#define ITEM_SLEEP  12
#define ITEM_BUTTON 13
#define ITEM_MOTION 14

void hook_change(void) {
  u32 it = MENU[4];
  if (it < ITEM_SLEEP) { menu_change(); return; }
  u32 sl = choice(), tg = opt_toggle(), sk = opt_stock();
  if (it == ITEM_SLEEP) { if (++sl >= NCHOICE) sl = 0; }
  else if (it == ITEM_BUTTON) tg ^= 1;
  else sk ^= 1;
  save(sl, tg, sk);
}

static void put(char *d, const char *s) { while ((*d++ = *s++)) {} }

void hook_draw(void) {
  u32 it = MENU[4];
  if (it < ITEM_SLEEP) { menu_draw(); return; }
  char lab[16], val[16];
  if (it == ITEM_SLEEP) {
    u32 c = choice();
    put(lab, "Sleep after");
    put(val, c == 0 ? "30 sec" : c == 1 ? "1 min" : c == 2 ? "2 min" : c == 3 ? "3 min" : "5 min");
  } else if (it == ITEM_BUTTON) {
    put(lab, "Run button");
    put(val, opt_toggle() ? "Click on/off" : "Hold");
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
#define SETTINGS  ((volatile u8 *)0x20000000u)   /* +0x23 torque gear */
#define LIMITS    ((const u16 *)0x080166f0u)     /* current limit per torque gear */
#define BAR_Y     115
#define BAR_W     12
#define BAR_H     28

static u32 bar_px(u32 cur, u32 lim) {
  u32 h = cur * BAR_H / lim;
  return h > BAR_H ? BAR_H : h;
}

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
  fb_flush();
}
