#!/usr/bin/env python3
"""Decodes MOTION.BIN (recorded with the "Record motion" menu page) into a CSV and a short summary.

usage: python3 tools/decode_motion.py MOTION.BIN [out.csv]

CSV columns: t (s), gx, gy, gz (deg/s, the three gyro axes), button (1 = run button down),
motor (1 = motor driven), current (raw motor current)."""
import sys, struct

def decode(data):
    if data[:4] != b'ESL1': raise SystemExit('No recording in this file.')
    scale, bias = struct.unpack_from('<ff', data, 4)
    hdr = dict(scale=scale, bias=bias, axis=data[12], threshold_deg=data[13], sleep_choice=data[14], stock_motion=data[15])
    rows, prev = [], None
    for i in range(16, len(data) - 3, 4):
        b = data[i:i + 4]
        if b == b'\xff\xff\xff\xff': break
        if b[0] == 0x80:
            if prev: rows += [prev] * b[1]
            continue
        g = [c * abs(c) / 16 for c in struct.unpack('3b', b[:3])]
        prev = (g[0], g[1], g[2], b[3] >> 7, (b[3] >> 6) & 1, (b[3] & 63) * 64)
        rows.append(prev)
    return hdr, rows

if __name__ == '__main__':
    if len(sys.argv) < 2: raise SystemExit(__doc__)
    hdr, rows = decode(open(sys.argv[1], 'rb').read())
    out = sys.argv[2] if len(sys.argv) > 2 else sys.argv[1].rsplit('.', 1)[0] + '.csv'
    with open(out, 'w') as f:
        f.write('t,gx,gy,gz,button,motor,current\n')
        for i, r in enumerate(rows): f.write('%.2f,%.3f,%.3f,%.3f,%d,%d,%d\n' % ((i * 0.02,) + r))
    held = sum(r[3] for r in rows)
    print('%d samples, %.1f s; run button held for %.1f s; motor on for %.1f s' % (len(rows), len(rows) * 0.02, held * 0.02, sum(r[4] for r in rows) * 0.02))
    print('settings:', hdr)
    print('wrote', out)
