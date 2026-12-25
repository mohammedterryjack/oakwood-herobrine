#!/usr/bin/env python3
"""Nextion NX3224K024 hardware probe for Oakwood / Tiny Town.

Run this on the Raspberry Pi once the Nextion is plugged in:

    python3 scripts/test_nextion.py                 # auto-detect port, 115200
    NEXTION_BAUD=921600 python3 scripts/test_nextion.py
    NEXTION_PORT=/dev/ttyUSB0 python3 scripts/test_nextion.py

It checks port detection, optional baud switching (with fallback to 115200),
draws the title, overworld and a dialogue screen, measures bytes and draw
time for a full transition / walking step / dialogue update, then listens for
touch coordinates for 15 seconds. Nothing else on the Pi is changed.
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "app"))

import game as G  # noqa: E402
import nextion as N  # noqa: E402
import renderer as R  # noqa: E402


def serial_bytes_per_sec(baud):
    return baud / 10.0  # 8N1


def measure(nx, img, label):
    t0 = time.time()
    n = nx.push(img)
    t_enc = time.time() - t0
    # wait until the OS has flushed bytes to the UART
    try:
        import termios
        termios.tcdrain(nx.fd)
    except Exception:
        pass
    t_all = time.time() - t0
    print(f"  {label:28s} {n:7d} bytes  encode {t_enc*1000:5.1f} ms  sent in {t_all:5.2f} s")
    return n


def main():
    port = N.find_port()
    print("Detected ports:", sorted(set(
        __import__("glob").glob("/dev/ttyUSB*") + __import__("glob").glob("/dev/ttyACM*"))) or "none")
    if not port:
        print("No Nextion serial port found. Set NEXTION_PORT=/dev/ttyUSB0 or check the USB cable.")
        return 1
    g = G.Game()
    nx = N.Nextion(g, R.render, port=port)
    if not nx.open():
        print("Could not open", port, nx.error)
        return 1
    print(f"Opened {port} at 115200 baud")
    print("Panel answers 'connect':", nx.ping())
    baud = nx.negotiate_baud()
    print(f"Requested baud {nx.want_baud}, using {baud}")
    for c in ("bkcmd=0", "sendxy=1"):
        nx.cmd(c)
        time.sleep(0.05)

    print("Drawing screens and measuring:")
    g.mode = "title"
    measure(nx, R.render(g), "full redraw: title")
    g.mode = "overworld"
    measure(nx, R.render(g), "transition title->overworld")
    g.px += 16
    measure(nx, R.render(g), "single walking step")
    g.start_conversation("normal_steve")
    measure(nx, R.render(g), "overworld -> dialogue")
    g.conv["text"] = "Hey. I'm Normal Steve. Just a normal guy doing normal things."
    g.conv["emotion"] = "SHOCKED"
    measure(nx, R.render(g), "dialogue update (white eyes)")

    print("Touch the screen now (listening 15 s)...")
    buf = b""
    end = time.time() + 15
    count = 0
    while time.time() < end:
        try:
            chunk = os.read(nx.fd, 256)
        except BlockingIOError:
            chunk = b""
        if chunk:
            buf += chunk
            events, buf = nx.parse(buf)
            for x, y, ev in events:
                count += 1
                print(f"  touch {'press' if ev == 1 else 'release'} at x={x} y={y}")
        else:
            time.sleep(0.01)
    print(f"Touch events received: {count}")
    print("Total bytes sent:", nx.stats["bytes"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
