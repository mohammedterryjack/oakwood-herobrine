"""Nextion NX3224K024 (Enhanced) USB-serial driver for Oakwood / Tiny Town.

No Windows editor / .tft file needed: the screen is driven live.
  * "sendxy=1" makes the panel report raw touch coordinates (0x67 packets),
    which are fed into the same handle_touch(x, y) the browser uses.
  * The 320x240 RGB framebuffer is converted to RGB565 and sent as
    "fill x,y,w,h,color" rectangles. Pass 2 uses 2D rectangle merging:
    identical-colour horizontal runs are extended vertically into maximal
    rectangles, and only rectangles overlapping pixels that changed since the
    last frame are sent (dirty-region diffing).
  * Baud: NEXTION_BAUD (default 115200). If a higher baud is requested the
    driver asks the panel to switch ("baud=N"), switches the host port and
    checks the panel still answers; otherwise it falls back to 115200.
If no Nextion is found the game runs in browser-only mode.
Uses only the Python standard library (termios) - no pyserial needed.
"""
import fcntl
import glob
import os
import struct
import sys
import threading
import time

try:
    import termios
except ImportError:  # non-POSIX
    termios = None

import numpy as np

END = b"\xff\xff\xff"

# Linux termios2 for arbitrary baud rates (e.g. 256000, which has no Bxxx constant)
TCGETS2 = 0x802C542A
TCSETS2 = 0x402C542B
BOTHER = 0o010000
CBAUD = 0o010017


def find_port():
    env = os.environ.get("NEXTION_PORT")
    if env:
        return env if os.path.exists(env) else None
    ports = sorted(glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*"))
    if ports:
        return ports[0]
    # Jetson Orin Nano 40-pin header UART1 (pins 8 TXD / 10 RXD). The device node
    # exists even when no Nextion is wired, so start_if_present() probes it first.
    if os.path.exists("/dev/ttyTHS1"):
        return "/dev/ttyTHS1"
    return None


def set_baud(fd, baud):
    """Set arbitrary baud. Returns True on success."""
    try:
        buf = fcntl.ioctl(fd, TCGETS2, bytes(44))
        vals = list(struct.unpack("4I8B2I", buf[:44]))
        vals[2] = (vals[2] & ~CBAUD) | BOTHER
        vals[9] = baud   # c_ispeed
        vals[10] = baud  # c_ospeed
        fcntl.ioctl(fd, TCSETS2, struct.pack("4I8B2I", *vals))
        return True
    except Exception:
        const = getattr(termios, "B%d" % baud, None) if termios else None
        if const is None:
            return False
        attrs = termios.tcgetattr(fd)
        attrs[4] = const
        attrs[5] = const
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
        return True


# ---------------------------------------------------------------- encoding
def _runs_in_row(row):
    """Yield (x0, x1, colour) runs for a 1-D array."""
    w = row.shape[0]
    idx = np.nonzero(row[1:] != row[:-1])[0] + 1
    starts = np.concatenate(([0], idx))
    ends = np.concatenate((idx, [w]))
    for a, b in zip(starts, ends, strict=True):
        yield int(a), int(b), int(row[a])


def rectangles_2d(cur):
    """Greedy 2D merge: identical runs at the same x-span on consecutive rows
    become one rectangle. Returns list of (x, y, w, h, colour)."""
    h, w = cur.shape
    rects = []
    active = {}  # (x0, x1, colour) -> y_start
    for y in range(h):
        new = {}
        for x0, x1, c in _runs_in_row(cur[y]):
            key = (x0, x1, c)
            if key in active:
                new[key] = active.pop(key)
            else:
                new[key] = y
        for (x0, x1, c), ys in active.items():
            rects.append((x0, ys, x1 - x0, y - ys, c))
        active = new
    for (x0, x1, c), ys in active.items():
        rects.append((x0, ys, x1 - x0, h - ys, c))
    return rects


def runs_1d(cur):
    """Pass-1 encoding: 1-pixel-tall horizontal runs. Returns rectangles."""
    h, w = cur.shape
    rects = []
    for y in range(h):
        for x0, x1, c in _runs_in_row(cur[y]):
            rects.append((x0, y, x1 - x0, 1, c))
    return rects


def cmd_bytes(rects):
    return b"".join(b"fill %d,%d,%d,%d,%d" % r + END for r in rects)


class Nextion:
    def __init__(self, game, render_fn, port=None, baud=None):
        self.game = game
        self.render = render_fn
        self.port = port or find_port()
        self.want_baud = int(baud or os.environ.get("NEXTION_BAUD", "115200"))
        self.baud = 115200
        self.fd = None
        self.prev = None
        self.running = False
        self.stats = {"frames": 0, "bytes": 0, "touches": 0, "last_frame_bytes": 0}
        self.error = None
        self.last_touch = None

    # ------------------------------------------------------------ serial
    def open(self):
        if not self.port or termios is None:
            return False
        fd = None
        try:
            fd = os.open(self.port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
            attrs = termios.tcgetattr(fd)
            attrs[0] = 0
            attrs[1] = 0
            attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
            attrs[3] = 0
            termios.tcsetattr(fd, termios.TCSANOW, attrs)
            self.fd = fd
            set_baud(fd, 115200)
            self.baud = 115200
            return True
        except Exception as e:
            if fd is not None:
                try:
                    os.close(fd)
                except Exception:
                    pass
            self.fd = None
            self.error = str(e)
            return False

    def stop(self):
        self.running = False
        fd = self.fd
        self.fd = None
        if fd is not None:
            try:
                os.close(fd)
            except Exception:
                pass

    def write(self, data, timeout=2.0):
        view = memoryview(data)
        deadline = time.time() + timeout
        while len(view):
            if self.fd is None:
                raise OSError("serial port closed")
            try:
                n = os.write(self.fd, view)
                if n <= 0:
                    raise OSError("serial write returned 0")
                view = view[n:]
            except BlockingIOError:
                if time.time() > deadline:
                    raise OSError("serial write timeout") from None
                time.sleep(0.002)
        self.stats["bytes"] += len(data)

    def cmd(self, s):
        self.write((s.encode("ascii") if isinstance(s, str) else s) + END)

    def read_for(self, secs):
        end = time.time() + secs
        buf = b""
        while time.time() < end:
            try:
                buf += os.read(self.fd, 512)
            except BlockingIOError:
                pass
            time.sleep(0.01)
        return buf

    def ping(self):
        """Ask the panel to report itself; True if it answers."""
        try:
            termios.tcflush(self.fd, termios.TCIFLUSH)
        except Exception:
            pass
        self.cmd("connect")
        resp = self.read_for(0.4)
        return b"comok" in resp or (len(resp) >= 4 and resp.endswith(END))

    def negotiate_baud(self):
        """Switch to self.want_baud if requested; fall back to 115200."""
        if self.want_baud == 115200:
            return self.baud
        self.cmd("baud=%d" % self.want_baud)
        time.sleep(0.1)
        if set_baud(self.fd, self.want_baud):
            self.baud = self.want_baud
            if self.ping():
                return self.baud
        # fallback: panel may still be at the new baud or at 115200
        try:
            self.cmd("baud=115200")
        except Exception:
            pass
        time.sleep(0.1)
        set_baud(self.fd, 115200)
        self.baud = 115200
        if not self.ping():
            # maybe the panel did switch; try the wanted baud once more
            set_baud(self.fd, self.want_baud)
            if self.ping():
                self.baud = self.want_baud
            else:
                set_baud(self.fd, 115200)
        return self.baud

    # ------------------------------------------------------------ drawing
    @staticmethod
    def to565(img):
        a = np.asarray(img.convert("RGB"), dtype=np.uint16)
        return ((a[..., 0] & 0xF8) << 8) | ((a[..., 1] & 0xFC) << 3) | (a[..., 2] >> 3)

    def encode_rects(self, cur, full=False):
        rects = rectangles_2d(cur)
        if self.prev is None or full or self.prev.shape != cur.shape:
            return rects
        dirty = cur != self.prev
        if not dirty.any():
            return []
        out = []
        for (x, y, w, h, c) in rects:
            if dirty[y:y + h, x:x + w].any():
                out.append((x, y, w, h, c))
        return out

    def encode(self, cur, full=False):
        return cmd_bytes(self.encode_rects(cur, full))

    def push(self, img, full=False):
        cur = self.to565(img)
        data = self.encode(cur, full)
        if data:
            self.write(data)
        self.stats["last_frame_bytes"] = len(data)
        self.stats["frames"] += 1
        self.prev = cur
        return len(data)

    # ------------------------------------------------------------ touch
    def parse(self, buf):
        """Parse incoming bytes; returns (events, remaining_buffer)."""
        events = []
        while True:
            i = buf.find(END)
            if i < 0:
                break
            pkt = buf[:i]
            buf = buf[i + 3:]
            if len(pkt) >= 6 and pkt[0] == 0x67:
                x = (pkt[1] << 8) | pkt[2]
                y = (pkt[3] << 8) | pkt[4]
                ev = pkt[5]
                events.append((x, y, ev))
        return events, buf

    def reader(self):
        buf = b""
        while self.running:
            try:
                chunk = os.read(self.fd, 256)
            except BlockingIOError:
                chunk = b""
            except OSError as e:
                self.error = str(e)
                sys.stderr.write("Nextion disconnected (%s) - switching to browser-only mode.\n" % e)
                self.stop()
                break
            except Exception as e:
                self.error = str(e)
                break
            if chunk:
                buf += chunk
                events, buf = self.parse(buf)
                for x, y, ev in events:
                    self.last_touch = (x, y, ev)
                    if ev == 1 and 0 <= x < 320 and 0 <= y < 240:
                        self.stats["touches"] += 1
                        try:
                            self.game.handle_touch(x, y)
                        except Exception as e:
                            sys.stderr.write("touch error: %r\n" % e)
                if len(buf) > 4096:
                    buf = buf[-64:]
            else:
                time.sleep(0.01)

    def loop(self, fps=15):
        period = 1.0 / fps
        last_full = time.time()
        while self.running:
            t0 = time.time()
            try:
                img = self.render(self.game)
                full = t0 - last_full > 60
                self.push(img, full)
                if full:
                    last_full = t0
            except Exception as e:
                self.error = str(e)
            dt = time.time() - t0
            time.sleep(max(0.005, period - dt))

    def start(self):
        if not self.open():
            return False
        self.running = True
        self.negotiate_baud()
        for c in ("bkcmd=0", "sendxy=1", "thsp=0"):
            self.cmd(c)
            time.sleep(0.05)
        self.cmd("cls 0")
        threading.Thread(target=self.reader, daemon=True).start()
        threading.Thread(target=self.loop, daemon=True).start()
        return True


def start_if_present(game, render_fn):
    """Start the Nextion driver if a panel is reachable; otherwise return None
    (browser-only mode). Never raises: a missing, unwired or permission-denied
    serial port must not stop the web mirror."""
    try:
        nx = Nextion(game, render_fn)
        if not nx.port:
            print("No Nextion detected - running in browser-only mode.", flush=True)
            return None
        if not os.access(nx.port, os.R_OK | os.W_OK):
            print("Nextion port %s is not accessible (permissions?) - running in browser-only mode." % nx.port, flush=True)
            return None
        if "ttyTHS" in os.path.basename(nx.port):
            # Header UART: only claim the panel if it answers, so an unwired
            # header does not start the draw/reader threads.
            if not nx.open():
                print("Could not open %s (%s) - running in browser-only mode." % (nx.port, nx.error), flush=True)
                return None
            answered = nx.ping()
            try:
                os.close(nx.fd)
            except Exception:
                pass
            nx.fd = None
            if not answered and os.environ.get("NEXTION_FORCE", "0") != "1":
                print("No Nextion answered on %s (not wired yet?) - running in browser-only mode." % nx.port, flush=True)
                return None
        if nx.start():
            print("Nextion connected on %s @ %d baud" % (nx.port, nx.baud), flush=True)
            return nx
        print("No Nextion detected on %s (%s) - running in browser-only mode." % (nx.port, nx.error), flush=True)
    except Exception as e:
        print("Nextion init failed (%s) - running in browser-only mode." % e, flush=True)
    return None
