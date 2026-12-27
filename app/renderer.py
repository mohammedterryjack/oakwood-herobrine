"""320x240 pixel renderer for Oakwood (Tiny Town: The Herobrine Incident).

Everything is drawn into one exact 320x240 RGB image with a crisp bitmap font,
so the browser mirror shows exactly those pixels.
"""
import time

from PIL import Image, ImageDraw

import sprites as S
from font import draw_text, text_width, wrap, fit

W, H = 320, 240
T = 16

BLACK = (16, 16, 24)
WHITE = (255, 255, 255)
INK = (24, 24, 32)
GREY = (120, 120, 132)
LGRAY = (214, 214, 222)
RED = (208, 48, 48)
YELLOW = (255, 214, 72)

# 20 x 15 tiles.  ',' = dirt path, '=' = cobble square, '.' = grass
MAP = [
    "....................",
    "....................",
    "....................",
    "....................",
    ".....,,,,,,,,,......",
    ".....,,,,,,,,,......",
    ".....,,=====,,......",
    ".....,,=====,,......",
    ".....,,=====,,......",
    ".....,,,,,,,,,......",
    "....................",
    "....................",
    "....................",
    "....................",
    "....................",
]

# Buildings: (label, x, y, w, h, style). Labels are short so signs stay clear.
BUILDINGS = [
    ("LIBRARY", 16, 6, 64, 48, "library"),
    ("TOWER", 132, 0, 56, 62, "tower"),
    ("SMITHY", 236, 6, 68, 48, "smithy"),
    ("TAVERN", 16, 138, 64, 48, "tavern"),
]

TUNNEL_TILE = (9, 7)   # top-left of the 2x2 tunnel


def _tile_hash(x, y):
    return (x * 7 + y * 13 + x * y * 3) % 11


class Town:
    def __init__(self):
        self.bg = Image.new("RGB", (W, H), (104, 168, 62))
        self.solid = [[False] * 20 for _ in range(15)]
        self.torch_spots = []
        self._paint_ground()
        self._paint_objects()

    def _paint_ground(self):
        bg = self.bg
        for ty in range(15):
            for tx in range(20):
                c = MAP[ty][tx]
                if c == ",":
                    t = S.PATH_TILES[_tile_hash(tx, ty) % 2]
                elif c == "=":
                    t = S.COBBLE_TILES[_tile_hash(tx, ty) % 2]
                else:
                    t = S.GRASS_TILES[[0, 1, 0, 2, 1, 0, 3, 0, 1, 2, 0][_tile_hash(tx, ty)]]
                bg.paste(t, (tx * T, ty * T))
        # path edges: subtle darker border where path meets grass
        d = ImageDraw.Draw(bg)
        edge = (104, 74, 44)

        def isp(tx, ty):
            return 0 <= tx < 20 and 0 <= ty < 15 and MAP[ty][tx] in ",="
        for ty in range(15):
            for tx in range(20):
                if not isp(tx, ty):
                    continue
                x, y = tx * T, ty * T
                if not isp(tx, ty - 1):
                    d.line([(x, y), (x + 15, y)], fill=edge)
                if not isp(tx, ty + 1):
                    d.line([(x, y + 15), (x + 15, y + 15)], fill=edge)
                if not isp(tx - 1, ty):
                    d.line([(x, y), (x, y + 15)], fill=edge)
                if not isp(tx + 1, ty):
                    d.line([(x + 15, y), (x + 15, y + 15)], fill=edge)

    def _mark_px(self, x0, y0, x1, y1):
        for ty in range(max(0, y0 // T), min(15, y1 // T + 1)):
            for tx in range(max(0, x0 // T), min(20, x1 // T + 1)):
                self.solid[ty][tx] = True

    def _mark_tile(self, tx, ty):
        if 0 <= tx < 20 and 0 <= ty < 15:
            self.solid[ty][tx] = True

    def _paint_objects(self):
        bg = self.bg
        # oak forest border around the village
        for tx in range(20):
            for ty in (0, 14):
                self._mark_tile(tx, ty)
        for ty in range(15):
            for tx in (0, 19):
                self._mark_tile(tx, ty)
        for b in BUILDINGS:
            draw_building(bg, *b)
            _, x, y, w, h, _ = b
            # only the footprint blocks: tiles whose centre is inside the building
            for ty in range(15):
                for tx in range(20):
                    cx, cy = tx * T + 8, ty * T + 8
                    if x <= cx < x + w and y <= cy < y + h + 2:
                        self.solid[ty][tx] = True
        # 2x2 dark stone tunnel in the square
        draw_tunnel(bg, TUNNEL_TILE[0] * T, TUNNEL_TILE[1] * T - 8)
        for tx in (TUNNEL_TILE[0], TUNNEL_TILE[0] + 1):
            for ty in (TUNNEL_TILE[1] - 1, TUNNEL_TILE[1]):
                self._mark_tile(tx, ty)
        # landmarks
        for (spr, tx, ty, dy) in [
            (S.DEAD_TREE, 17, 9, -2),
            (S.DEAD_TREE, 2, 9, -2),
            (S.PYRAMID, 17, 11, 0),
            (S.CRAFTING, 2, 11, 0),
            (S.CHEST, 17, 5, 0),
            (S.OAK_TREE, 6, 11, -2),
            (S.OAK_TREE, 13, 11, -2),
            (S.FLOWER_RED, 3, 6, 0),
            (S.FLOWER_RED, 16, 3, 0),
        ]:
            S.blit(bg, spr, tx * T, ty * T + dy)
            self._mark_tile(tx, ty)
        # redstone torches (drawn each frame so they can flicker) - mark positions
        for (tx, ty) in [(4, 6), (15, 6), (7, 9), (12, 9)]:
            self.torch_spots.append((tx * T, ty * T))
            self._mark_tile(tx, ty)
        # forest border on top
        for tx in range(20):
            S.blit(bg, S.OAK_TREE, tx * T, 0 * T - 2)
            S.blit(bg, S.OAK_TREE, tx * T, 14 * T - 2)
        for ty in range(1, 14):
            S.blit(bg, S.OAK_TREE, 0, ty * T - 2)
            S.blit(bg, S.OAK_TREE, 19 * T, ty * T - 2)


def block_fill(d, x0, y0, x1, y1, base, dark, light, seed=0, step=4):
    d.rectangle([x0, y0, x1, y1], fill=base)
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            h = (x * 3 + y * 5 + (x // step) * 7 + (y // step) * 11 + seed) % 13
            if h == 0:
                d.point((x, y), fill=dark)
            elif h == 6:
                d.point((x, y), fill=light)


def _log_column(d, x, y0, y1):
    d.rectangle([x, y0, x + 3, y1], fill=(124, 84, 44))
    d.line([(x, y0), (x, y1)], fill=(92, 62, 32))
    d.line([(x + 3, y0), (x + 3, y1)], fill=(92, 62, 32))
    for yy in range(y0 + 2, y1, 5):
        d.point((x + 1 + (yy // 5) % 2, yy), fill=(162, 116, 64))


def _planks(d, x0, y0, x1, y1):
    block_fill(d, x0, y0, x1, y1, (184, 140, 80), (150, 108, 58), (200, 158, 96), 3)
    for yy in range(y0 + 3, y1, 4):
        d.line([(x0, yy), (x1, yy)], fill=(140, 100, 52))


def _cobble(d, x0, y0, x1, y1):
    block_fill(d, x0, y0, x1, y1, (128, 128, 128), (96, 96, 96), (160, 160, 160), 5)
    for yy in range(y0 + 4, y1, 5):
        d.line([(x0, yy), (x1, yy)], fill=(90, 90, 90))
    for yy in range(y0, y1, 5):
        off = 3 if ((yy - y0) // 5) % 2 else 0
        for xx in range(x0 + off, x1, 6):
            d.line([(xx, yy), (xx, min(y1, yy + 4))], fill=(90, 90, 90))


def _stone_bricks(d, x0, y0, x1, y1):
    block_fill(d, x0, y0, x1, y1, (126, 126, 126), (104, 104, 104), (146, 146, 146), 2)
    for i, yy in enumerate(range(y0, y1 + 1, 4)):
        d.line([(x0, yy), (x1, yy)], fill=(82, 82, 82))
        off = 0 if i % 2 == 0 else 4
        for xx in range(x0 + off, x1, 8):
            d.line([(xx, yy), (xx, min(y1, yy + 3))], fill=(82, 82, 82))


def _window(d, x, y, w=10, h=9, glass=(160, 210, 235)):
    d.rectangle([x, y, x + w - 1, y + h - 1], fill=(62, 42, 22))
    d.rectangle([x + 1, y + 1, x + w - 2, y + h - 2], fill=glass)
    d.line([(x + w // 2, y + 1), (x + w // 2, y + h - 2)], fill=(62, 42, 22))
    d.line([(x + 1, y + h // 2), (x + w - 2, y + h // 2)], fill=(62, 42, 22))
    d.point((x + 2, y + 2), fill=(230, 246, 255))


def _bookshelf(d, x, y, w=10, h=10):
    d.rectangle([x, y, x + w - 1, y + h - 1], fill=(92, 62, 32))
    cols = [(180, 50, 40), (50, 90, 170), (70, 140, 60), (210, 180, 60), (140, 70, 150)]
    for row, yy in enumerate((y + 1, y + 5)):
        d.rectangle([x + 1, yy, x + w - 2, yy + 3], fill=(40, 28, 16))
        xx = x + 1
        k = row
        while xx < x + w - 2:
            c = cols[k % len(cols)]
            d.line([(xx, yy), (xx, yy + 2)], fill=c)
            xx += 1
            k += 1
        d.line([(x + 1, yy + 3), (x + w - 2, yy + 3)], fill=(124, 84, 44))


def _door(d, x, y, w=12, h=16, col=(110, 74, 38)):
    d.rectangle([x, y, x + w - 1, y + h - 1], fill=(52, 34, 18))
    d.rectangle([x + 1, y + 1, x + w - 2, y + h - 1], fill=col)
    d.line([(x + w // 2, y + 1), (x + w // 2, y + h - 1)], fill=(80, 52, 26))
    d.point((x + w - 3, y + h // 2), fill=(60, 60, 66))


def sign(img, cx, y, text, fg=(255, 236, 190), bg=(70, 46, 24)):
    """Wooden sign centred on cx. Drawn last so nothing overlaps it."""
    w = text_width(text) + 6
    x = cx - w // 2
    d = ImageDraw.Draw(img)
    d.rectangle([x, y, x + w - 1, y + 10], fill=(30, 20, 12))
    d.rectangle([x + 1, y + 1, x + w - 2, y + 9], fill=bg)
    d.line([(x + 1, y + 1), (x + w - 2, y + 1)], fill=(100, 68, 36))
    draw_text(img, x + 3, y + 2, text, fg)
    return (x, y, x + w - 1, y + 10)


SIGN_RECTS = {}


def draw_building(img, label, x, y, w, h, style):
    d = ImageDraw.Draw(img)
    K = (28, 24, 32)
    if style == "tower":
        # stone brick watchtower with crenellations
        _stone_bricks(d, x + 6, y + 6, x + w - 7, y + h - 1)
        d.rectangle([x + 6, y + 6, x + w - 7, y + h - 1], outline=K)
        # crenellations
        d.rectangle([x + 3, y + 2, x + w - 4, y + 8], fill=K)
        d.rectangle([x + 4, y + 3, x + w - 5, y + 7], fill=(126, 126, 126))
        for xx in range(x + 8, x + w - 8, 8):
            d.rectangle([xx, y + 3, xx + 3, y + 5], fill=(70, 120, 50))  # gaps -> sky? use grass tone
        # moss
        for (mx, my) in ((x + 9, y + 20), (x + w - 12, y + 30), (x + 10, y + 44)):
            d.point((mx, my), fill=(70, 120, 50)); d.point((mx + 1, my + 1), fill=(70, 120, 50))
        # window slit
        d.rectangle([x + w // 2 - 2, y + 14, x + w // 2 + 1, y + 22], fill=K)
        d.rectangle([x + w // 2 - 1, y + 15, x + w // 2, y + 21], fill=(255, 214, 92))
        # door
        _door(d, x + w // 2 - 6, y + h - 16, 12, 16, (96, 96, 104))
        SIGN_RECTS[label] = sign(img, x + w // 2, y + 26, label)
        return

    roof_h = 18
    cx = x + w // 2
    # walls
    if style == "library":
        _planks(d, x + 2, y + roof_h - 2, x + w - 3, y + h - 1)
    elif style == "smithy":
        _cobble(d, x + 2, y + roof_h - 2, x + w - 3, y + h - 1)
    else:  # tavern
        _planks(d, x + 2, y + roof_h - 2, x + w - 3, y + h - 1)
    d.rectangle([x + 2, y + roof_h - 2, x + w - 3, y + h - 1], outline=K)
    # oak log corner posts
    _log_column(d, x + 2, y + roof_h - 1, y + h - 2)
    _log_column(d, x + w - 6, y + roof_h - 1, y + h - 2)
    # blocky stepped roof
    roof_cols = {
        "library": ((150, 60, 40), (116, 42, 30), (176, 80, 54)),
        "smithy": ((96, 96, 104), (70, 70, 78), (124, 124, 132)),
        "tavern": ((124, 84, 44), (92, 62, 32), (150, 104, 56)),
    }[style]
    steps = 4
    for i in range(steps):
        inset = (steps - 1 - i) * 3
        yy0 = y + 1 + i * (roof_h // steps)
        yy1 = y + (i + 1) * (roof_h // steps)
        d.rectangle([x + inset, yy0, x + w - 1 - inset, yy1], fill=K)
        d.rectangle([x + inset + 1, yy0 + 1, x + w - 2 - inset, yy1], fill=roof_cols[0])
        d.line([(x + inset + 1, yy1), (x + w - 2 - inset, yy1)], fill=roof_cols[1])
        for xx in range(x + inset + 3, x + w - 3 - inset, 6):
            d.point((xx, yy0 + 2), fill=roof_cols[2])
    # chimney for smithy / tavern
    if style in ("smithy", "tavern"):
        cxx = x + w - 18
        d.rectangle([cxx, y - 3, cxx + 6, y + 6], fill=K)
        d.rectangle([cxx + 1, y - 2, cxx + 5, y + 6], fill=(110, 110, 116))
    # door and windows
    door_y = y + h - 16
    _door(d, cx - 6, door_y)
    if style == "library":
        _bookshelf(d, x + 7, door_y + 2)
        _bookshelf(d, x + w - 17, door_y + 2)
    elif style == "smithy":
        # furnace with glowing lava
        fx = x + 7
        d.rectangle([fx, door_y + 2, fx + 9, door_y + 12], fill=K)
        d.rectangle([fx + 1, door_y + 3, fx + 8, door_y + 11], fill=(90, 90, 96))
        d.rectangle([fx + 3, door_y + 6, fx + 6, door_y + 10], fill=(255, 140, 40))
        d.point((fx + 4, door_y + 7), fill=(255, 220, 90))
        _window(d, x + w - 17, door_y + 2, glass=(255, 200, 90))
    else:
        _window(d, x + 7, door_y + 2, glass=(255, 206, 100))
        _window(d, x + w - 17, door_y + 2, glass=(255, 206, 100))
    # sign on the wall above the door, clear of windows and roof
    SIGN_RECTS[label] = sign(img, cx, y + roof_h + 1, label)


def draw_tunnel(img, x, y):
    """Mysterious 2x2 dark stone tunnel entrance (32px wide)."""
    d = ImageDraw.Draw(img)
    K = (20, 18, 24)
    _cobble(d, x, y + 4, x + 31, y + 31)
    d.rectangle([x, y + 4, x + 31, y + 31], outline=K)
    d.rectangle([x + 1, y + 2, x + 30, y + 5], fill=(150, 150, 150))
    # dark opening: 2 blocks wide
    d.rectangle([x + 6, y + 8, x + 25, y + 31], fill=K)
    d.rectangle([x + 8, y + 10, x + 23, y + 31], fill=(8, 8, 12))
    d.rectangle([x + 10, y + 14, x + 21, y + 31], fill=(0, 0, 0))
    # faint steps going down
    d.line([(x + 10, y + 24), (x + 21, y + 24)], fill=(34, 34, 42))
    d.line([(x + 12, y + 28), (x + 19, y + 28)], fill=(26, 26, 32))
    # redstone dust specks near the rim
    d.point((x + 3, y + 28), fill=(200, 30, 30))
    d.point((x + 28, y + 26), fill=(200, 30, 30))


TOWN = Town()


# ------------------------------------------------------------------ screens
EMOTION_BADGE = {
    "NEUTRAL": ("NEUTRAL", (250, 236, 206), INK),
    "HAPPY": ("HAPPY!", (255, 214, 72), INK),
    "SHOCKED": ("SHOCKED!", (150, 200, 240), INK),
    "ANGRY": ("ANGRY!", (208, 56, 52), WHITE),
}


def _panel(img, x0, y0, x1, y1, fill=(250, 250, 252)):
    """Black panel with white double border (Omori-style)."""
    d = ImageDraw.Draw(img)
    d.rectangle([x0, y0, x1, y1], fill=(8, 8, 12))
    d.rectangle([x0, y0, x1, y1], outline=WHITE)
    d.rectangle([x0 + 2, y0 + 2, x1 - 2, y1 - 2], outline=WHITE)
    d.rectangle([x0 + 3, y0 + 3, x1 - 3, y1 - 3], fill=fill)


def _shadow(img, cx, by, w=12):
    d = ImageDraw.Draw(img)
    d.ellipse([cx - w // 2, by - 2, cx + w // 2, by + 1], fill=(70, 120, 44))


def _big_text(img, text, cx, y, color, scale, shadow=None, bg=(0, 0, 0)):
    tw = text_width(text)
    tmp = Image.new("RGB", (tw + 2, 9), bg)
    draw_text(tmp, 0, 0, text, color, shadow=shadow)
    big = tmp.resize(((tw + 2) * scale, 9 * scale), Image.NEAREST)
    img.paste(big, (cx - big.width // 2, y))
    return big.width


def draw_title(img, t):
    # night-time oakwood backdrop
    img.paste((18, 22, 44), (0, 0, W, H))
    d = ImageDraw.Draw(img)
    # stars
    for i in range(40):
        sx, sy = (i * 67) % W, (i * 41) % 150
        if (i + int(t * 2)) % 7:
            d.point((sx, sy), fill=(220, 226, 255) if i % 3 else (150, 160, 210))
    # moon (blocky)
    d.rectangle([24, 14, 45, 35], fill=(236, 236, 214))
    d.rectangle([28, 20, 32, 24], fill=(206, 206, 184))
    d.rectangle([36, 27, 40, 31], fill=(206, 206, 184))
    # ground silhouette
    d.rectangle([0, 196, W, H], fill=(22, 40, 22))
    for tx in range(0, 320, 16):
        S.blit(img, _dark_oak(), tx, 182)
    # Herobrine silhouette in the middle, eyes flicker
    sil = S.herobrine_silhouette(4)
    sx = (W - sil.width) // 2
    S.blit(img, sil, sx, 112)
    # soft glow halo around the white eyes
    if int(t * 3) % 5 != 4:
        for ex in (sx + 24, sx + 48):
            for dx, dy in ((-2, 2), (10, 2), (4, -2), (4, 10)):
                d.point((ex + dx, 128 + dy), fill=(120, 140, 190))
    else:
        # blink: cover eyes briefly
        d.rectangle([sx + 24, 128, sx + 56, 136], fill=(10, 10, 16))
    # glow around eyes
    # title text
    _big_text(img, "OAKWOOD", W // 2, 14, (236, 236, 220), 4, shadow=(70, 70, 90), bg=(18, 22, 44))
    _big_text(img, "HEROBRINE?", W // 2, 56, (255, 255, 255), 3, shadow=(120, 20, 20), bg=(18, 22, 44))
    s = "Tiny Town: The Herobrine Incident"
    draw_text(img, (W - text_width(s)) // 2, 90, s, (200, 206, 240))
    s = "TAP TO START"
    draw_text(img, (W - text_width(s)) // 2, 212, s, (255, 236, 150) if int(t * 2) % 2 == 0 else (214, 196, 120))
    s = "One of 5 is Herobrine. 8 turns till midnight!"
    draw_text(img, (W - text_width(s)) // 2, 226, s, (150, 160, 200))


_DARK_OAK = None


def _dark_oak():
    global _DARK_OAK
    if _DARK_OAK is None:
        img = S.OAK_TREE.copy()
        px = img.load()
        for y in range(img.height):
            for x in range(img.width):
                r, g, b, a = px[x, y]
                if a:
                    px[x, y] = (r // 4, g // 4 + 6, b // 4 + 8, a)
        _DARK_OAK = img
    return _DARK_OAK


def _dpad(img, pressed):
    d = ImageDraw.Draw(img)
    from game import DPAD
    d.rectangle([1, 183, 57, 239], fill=(30, 34, 50))
    d.rectangle([1, 183, 57, 239], outline=(10, 10, 16))
    for name, (x0, y0, x1, y1) in DPAD.items():
        fill = (255, 226, 120) if pressed == "dpad_" + name else (226, 230, 240)
        d.rectangle([x0, y0, x1, y1], fill=(12, 12, 20))
        d.rectangle([x0 + 1, y0 + 1, x1 - 1, y1 - 1], fill=fill)
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        a = (40, 44, 64)
        if name == "up":
            d.polygon([(cx, cy - 4), (cx - 4, cy + 3), (cx + 4, cy + 3)], fill=a)
        elif name == "down":
            d.polygon([(cx, cy + 4), (cx - 4, cy - 3), (cx + 4, cy - 3)], fill=a)
        elif name == "left":
            d.polygon([(cx - 4, cy), (cx + 3, cy - 4), (cx + 3, cy + 4)], fill=a)
        else:
            d.polygon([(cx + 4, cy), (cx - 3, cy - 4), (cx - 3, cy + 4)], fill=a)
    d.rectangle([20, 202, 38, 220], fill=(200, 206, 220))
    d.ellipse([26, 208, 32, 214], fill=(160, 166, 184))


def _small_button(img, rect, label, pressed=False, fill=(250, 250, 252)):
    x0, y0, x1, y1 = rect
    d = ImageDraw.Draw(img)
    if pressed:
        fill = (255, 226, 120)
    d.rectangle([x0 - 1, y0 - 1, x1 + 1, y1 + 1], fill=(10, 10, 16))
    d.rectangle([x0, y0, x1, y1], fill=INK)
    d.rectangle([x0 + 1, y0 + 1, x1 - 1, y1 - 1], fill=fill)
    d.line([(x0 + 1, y1 - 1), (x1 - 1, y1 - 1)], fill=(190, 194, 206))
    tw = text_width(label)
    draw_text(img, (x0 + x1 + 1 - tw) // 2, (y0 + y1 + 1 - 7) // 2, label, INK)



TINT = {
    "DAY": None,
    "DUSK": ((255, 150, 90), 0.24),
    "NIGHT": ((18, 24, 80), 0.52),
}


def apply_phase(img, phase, t):
    tint = TINT.get(phase)
    if not tint:
        return
    col, a = tint
    overlay = Image.new("RGB", img.size, col)
    img.paste(Image.blend(img, overlay, a), (0, 0))
    if phase == "NIGHT":
        # a few stars twinkle in the dark sky strip at the top corners
        d = ImageDraw.Draw(img)
        for i in range(14):
            x, y = 100 + (i * 29) % 130, 1 + (i * 7) % 11
            if (i + int(t * 2)) % 3:
                d.point((x, y), fill=(230, 235, 255))


def _pill(img, x, y, text, fg, right=False):
    d = ImageDraw.Draw(img)
    bw = text_width(text) + 8
    x0 = x - bw if right else x
    d.rectangle([x0, y, x0 + bw, y + 11], fill=(16, 18, 40))
    d.rectangle([x0, y, x0 + bw, y + 11], outline=WHITE)
    draw_text(img, x0 + 4, y + 2, text, fg)
    return x0, x0 + bw


PHASE_COL = {"DAY": (255, 236, 150), "DUSK": (255, 170, 110), "NIGHT": (170, 190, 255)}
PANIC_COL = [(120, 225, 160), (255, 220, 110), (255, 150, 75), (255, 95, 85)]


def _panic_col(panic):
    return PANIC_COL[max(0, min(len(PANIC_COL) - 1, int(panic)))]


def _panic_pips(img, x, y, panic, max_panic=3):
    d = ImageDraw.Draw(img)
    col = _panic_col(panic)
    lbl = "PANIC"
    draw_text(img, x, y, lbl, col)
    px0 = x + text_width(lbl) + 4
    for i in range(max_panic):
        rx = px0 + i * 7
        fill = col if i < panic else (42, 46, 68)
        d.rectangle([rx, y, rx + 5, y + 6], fill=fill, outline=(210, 214, 230))
    return px0 + max_panic * 7 - x


def _panic_pill(img, cx, y, panic, max_panic=3):
    d = ImageDraw.Draw(img)
    lbl = "LOCK!" if panic >= max_panic else "PANIC"
    col = _panic_col(panic)
    inner_w = text_width(lbl) + 4 + max_panic * 7 - 2
    bw = inner_w + 8
    x0 = cx - bw // 2
    d.rectangle([x0, y, x0 + bw, y + 11], fill=(16, 18, 40))
    d.rectangle([x0, y, x0 + bw, y + 11], outline=col if panic >= max_panic else WHITE)
    draw_text(img, x0 + 4, y + 2, lbl, col)
    px0 = x0 + 4 + text_width(lbl) + 4
    for i in range(max_panic):
        rx = px0 + i * 7
        fill = col if i < panic else (42, 46, 68)
        d.rectangle([rx, y + 2, rx + 5, y + 8], fill=fill, outline=(200, 206, 224))


def draw_overworld(img, g, t):
    import game as GM
    img.paste(TOWN.bg, (0, 0))
    flick = int(t * 6) % 3 == 0
    for (x, y) in TOWN.torch_spots:
        S.blit(img, S.REDSTONE_TORCH_GLOW if flick else S.REDSTONE_TORCH, x, y)
    chars = []
    frame = int(t * 2) % 2
    for n, (tx, ty) in GM.NPC_POS.items():
        chars.append((ty * T + 16, "npc", n, tx * T, ty * T - 5))
    chars.append((g.py + 22, "player", None, g.px, g.py))
    chars.sort(key=lambda c: c[0])
    for _, kind, n, x, y in chars:
        if kind == "player":
            f = int(g.step_t * 8) % 2 if g.moving else 0
            if g.facing == "right":
                spr = S.PLAYER["side"][f].transpose(Image.FLIP_LEFT_RIGHT)
            else:
                spr = S.PLAYER[g.facing if g.facing != "left" else "side"][f]
            _shadow(img, int(x) + 8, int(y) + 20)
            S.blit(img, spr, int(x), int(y))
        else:
            spr = S.NPC[n][frame]
            _shadow(img, int(x) + 8, int(y) + 20, 14 if n == "grim" else 12)
            S.blit(img, spr, int(x), int(y))
    ptx, pty = g.tile_of_player()
    for n, (tx, ty) in GM.NPC_POS.items():
        dist = abs(tx - ptx) + abs(ty - pty)
        top = ty * T - 5
        if g.closed[n]:
            continue
        if not g.met[n]:
            S.blit(img, S.BUBBLE_NEW, tx * T + 5, top - 10 - (int(t * 2) % 2))
        elif dist <= 3:
            S.blit(img, S.BUBBLE_TALK, tx * T + 4, top - 9 + (int(t * 4) % 2))
    # sparkle on omens not yet inspected
    d = ImageDraw.Draw(img)
    for o, tiles in GM.OMEN_TILES.items():
        if o in g.omens_found:
            continue
        tx, ty = tiles[0]
        if o == "tunnel":
            sx, sy = tx * T + 30, ty * T - 8
        elif o == "tree":
            sx, sy = tx * T + 13, ty * T - 4
        elif o == "pyramid":
            sx, sy = tx * T + 14, ty * T - 2
        else:
            sx, sy = tx * T + 12, ty * T - 2
        if (int(t * 3) + len(o)) % 3:
            c = (255, 255, 220)
            d.point((sx, sy - 2), fill=c); d.point((sx, sy + 2), fill=c)
            d.point((sx - 2, sy), fill=c); d.point((sx + 2, sy), fill=c)
            d.point((sx, sy), fill=(255, 255, 255))
    # day -> dusk -> night atmosphere
    apply_phase(img, g.phase, t)
    # HUD pinned to the very top, clear of the building signs (which start at y=25)
    clock = f"{g.phase} - {g.left} LEFT" if g.left != 1 else f"{g.phase} - 1 LEFT"
    if g.left == 2:
        clock = f"{g.phase} - 2 LEFT!"
    elif g.left == 1:
        clock = "LAST TURN!"
    elif g.left == 0:
        clock = "MIDNIGHT"
    _pill(img, 3, 1, clock, (255, 120, 90) if g.left <= 2 else PHASE_COL[g.phase])
    _panic_pill(img, 168, 1, g.panic, GM.MAX_PANIC)
    found = len(g.known_claim) + len(g.known_seen) + (1 if g.omens_found else 0)
    _pill(img, W - 3, 1, f"NOTES {found}", (255, 230, 140), right=True)
    near = g.nearby_npc()
    o = None if near else g.nearby_omen()
    if near:
        s = "Tap TALK: speak to " + GM.NAMES[near]
    elif o:
        import mystery as M
        s = "Tap CHECK: inspect " + M.OMEN_NAME[o]
    else:
        s = None
    if s:
        _pill(img, 62, 222, fit(s, 190, 1)[0], WHITE)
    if g.toast:
        s = fit(g.toast, 240, 1)[0]
        bw = text_width(s) + 10
        x0 = (W - bw) // 2
        d.rectangle([x0, 168, x0 + bw, 180], fill=(16, 18, 40))
        d.rectangle([x0, 168, x0 + bw, 180], outline=WHITE)
        draw_text(img, x0 + 5, 170, s, (255, 236, 150))
    _dpad(img, g.pressed)
    if near:
        talk_lbl, talk_bg = "TALK", (255, 240, 200)
    elif o:
        talk_lbl, talk_bg = "CHECK", (215, 248, 232)
    else:
        talk_lbl, talk_bg = "TALK", (210, 212, 222)
    _small_button(img, GM.BTN_TALK, talk_lbl, g.pressed == "talk", talk_bg)
    _small_button(img, GM.BTN_CLUES, "NOTES", g.pressed == "clues", (220, 236, 255))


def draw_inspect(img, g, t):
    import game as GM
    import mystery as M
    draw_overworld(img, g, t)
    ins = g.inspect or {"omen": "tunnel", "lines": [], "place": ""}
    _panel(img, 14, 60, 306, 180, (250, 250, 252))
    d = ImageDraw.Draw(img)
    title = "INSPECT: " + M.OMEN_NAME[ins["omen"]].upper()
    draw_text(img, (W - text_width(title)) // 2, 68, title, (150, 50, 40))
    d.line([(30, 79), (290, 79)], fill=INK)
    lines = wrap(" ".join(ins["lines"]), 270)
    for i, ln in enumerate(lines[:4]):
        draw_text(img, (W - text_width(ln)) // 2, 86 + i * 11, ln, INK)
    s = "Notebook: Herobrine was " + M.AT[ins["place"]] + "."
    draw_text(img, (W - text_width(s)) // 2, 136, s, (40, 90, 160))
    s2 = "(Inspecting is free - no time passes)" if ins.get("first") else "(Already in your notebook)"
    draw_text(img, (W - text_width(s2)) // 2, 148, s2, GREY)
    _small_button(img, GM.INSPECT_OK, "OK", False, (255, 236, 150))


def _emotion_badge(img, x, y, emotion):
    label, bg, fg = EMOTION_BADGE[emotion]
    w = text_width(label) + 10
    d = ImageDraw.Draw(img)
    d.rectangle([x, y, x + w, y + 13], fill=WHITE)
    d.rectangle([x + 1, y + 1, x + w - 1, y + 12], fill=bg)
    draw_text(img, x + 5, y + 3, label, fg)
    return w


TACTIC_COL = [(40, 140, 60), (190, 50, 40), (150, 90, 190)]


def draw_dialogue(img, g, t):
    import game as GM
    import mystery as M
    c = g.conv
    n = c["npc"]
    d = ImageDraw.Draw(img)
    img.paste((14, 14, 22), (0, 0, W, H))
    px = img.load()
    for y in range(0, H, 4):
        for x in range((y // 4) % 2 * 2, W, 4):
            px[x, y] = (22, 22, 34)
    glow = bool(c.get("glow")) and c["emotion"] in ("SHOCKED", "ANGRY")
    d.rectangle([6, 6, 89, 89], fill=WHITE)
    d.rectangle([8, 8, 87, 87], fill=(8, 8, 12))
    d.rectangle([9, 9, 86, 86], outline=WHITE)
    port = S.portrait(n, c["emotion"], glow)
    img.paste(port, (12, 12), port)
    name = GM.NAMES[n]
    d.rectangle([6, 92, 89, 106], fill=WHITE)
    d.rectangle([7, 93, 88, 105], fill=(8, 8, 12))
    draw_text(img, (6 + 89 - text_width(name)) // 2 + 1, 95, name, WHITE)
    _emotion_badge(img, 98, 10, c["emotion"])
    clock = f"{g.phase} {g.left} LEFT"
    draw_text(img, GM.LEAVE_RECT[0] - 8 - text_width(clock), 11, clock, PHASE_COL[g.phase])
    # notebook summary for this villager + Town Panic pips
    y = 30
    draw_text(img, 100, y, "NOTEBOOK:", (255, 226, 120))
    _panic_pips(img, 226, y, g.panic, GM.MAX_PANIC)
    y += 11
    if n in g.known_claim:
        s = "Says: " + M.AT[g.known_claim[n]]
    else:
        s = "Says: ???"
    draw_text(img, 100, y, s, (230, 232, 244) if n in g.known_claim else (150, 156, 180)); y += 10
    if n in g.known_seen:
        who, p = g.known_seen[n]
        draw_text(img, 100, y, "Saw: " + GM.NAMES[who], (230, 232, 244)); y += 10
        draw_text(img, 124, y, M.AT[p], (230, 232, 244)); y += 10
    else:
        draw_text(img, 100, y, "Saw: ???", (150, 156, 180)); y += 10
    if g.omens_found:
        s = "Omens: " + M.AT[g.case.omen_place()]
        col = (230, 232, 244)
    else:
        s, col = "Omens: not checked", (150, 156, 180)
    draw_text(img, 100, y, s, col); y += 11
    if glow:
        draw_text(img, 100, y, "Eyes glowed WHITE!", (255, 255, 255))
    elif g.closed[n]:
        draw_text(img, 100, y, "Won't talk to you.", (240, 120, 110))
    elif g.confront_evidence(n):
        draw_text(img, 100, y, "Story conflicts!", (255, 170, 90))
    elif n in g.defected_by:
        draw_text(img, 100, y, "Defected on TRUST!", (255, 165, 90))
    elif g.screened.get(n) == "warm":
        draw_text(img, 100, y, "Read: seems warm", (130, 230, 150))
    elif g.screened.get(n) == "guarded":
        draw_text(img, 100, y, "Read: guarded", (255, 185, 100))
    _small_button(img, GM.LEAVE_RECT, "LEAVE", g.pressed == "leave")
    _panel(img, 4, 110, 315, 152, (250, 250, 252))
    lines = fit(c["text"], 296, 3)
    for i, ln in enumerate(lines[:3]):
        draw_text(img, 12, 117 + i * 11, ln, INK)
    warn = c.get("warn") if g.left in (1, 2) else None
    if warn and not (c.get("flash") and time.time() < c.get("flash_until", 0) and c.get("flash") != warn):
        s = warn
        bw = text_width(s) + 10
        x0 = 313 - bw
        d.rectangle([x0, 100, 313, 112], fill=(255, 120, 90))
        d.rectangle([x0, 100, 313, 112], outline=INK)
        draw_text(img, x0 + 5, 103, s, WHITE)
    elif c.get("flash") and time.time() < c.get("flash_until", 0):
        s = c["flash"]
        bw = text_width(s) + 10
        x0 = 313 - bw
        if "DEFECTED" in s or "LOCKDOWN" in s:
            fbg, ffg = (235, 85, 70), WHITE
        elif "MUTUAL TRUST" in s:
            fbg, ffg = (95, 210, 125), INK
        elif "PANIC -1" in s:
            fbg, ffg = (120, 210, 235), INK
        else:
            fbg, ffg = (255, 214, 72), INK
        d.rectangle([x0, 100, 313, 112], fill=fbg)
        d.rectangle([x0, 100, 313, 112], outline=INK)
        draw_text(img, x0 + 5, 103, s, ffg)
    blocked = g.closed[n] or g.left <= 0
    for i, rect in enumerate(GM.CHOICE_RECTS):
        x0, y0, x1, y1 = rect
        if c["thinking"]:
            d.rectangle([x0, y0, x1, y1], fill=(60, 60, 76))
            d.rectangle([x0 + 1, y0 + 1, x1 - 1, y1 - 1], fill=(34, 34, 48))
            if i == 0 and c.get("picked"):
                asked = "You: " + c["picked"].split(": ", 1)[-1]
                draw_text(img, x0 + 8, (y0 + y1 - 7) // 2, fit(asked, 294, 1)[0], (200, 210, 235))
            elif i == 1:
                dots = "." * (1 + int(t * 3) % 3)
                msg = f"{GM.NAMES[n]} is thinking {dots}"
                base_w = text_width(f"{GM.NAMES[n]} is thinking ...")
                draw_text(img, (W - base_w) // 2, (y0 + y1 - 7) // 2, msg, (255, 236, 150))
            continue
        pressed = g.pressed == f"choice{i}"
        trust_locked = (not blocked) and i == 0 and g.panic >= GM.MAX_PANIC
        if pressed and not trust_locked:
            fill = (255, 236, 150)
        elif blocked or trust_locked:
            fill = (212, 206, 212) if trust_locked else (200, 200, 206)
        else:
            fill = (250, 250, 252)
        d.rectangle([x0, y0, x1, y1], fill=WHITE)
        d.rectangle([x0 + 1, y0 + 1, x1 - 1, y1 - 1], fill=fill)
        d.rectangle([x0 + 2, y0 + 2, x1 - 2, y1 - 2], outline=(8, 8, 12))
        d.rectangle([x0 + 3, y0 + 3, x1 - 3, y1 - 3], fill=fill)
        draw_text(img, x0 + 8, (y0 + y1 - 7) // 2, f"[{i + 1}]", (140, 80, 80) if trust_locked else (180, 60, 40))
        if blocked:
            if i == 1:
                msg = "They won't talk any more. LEAVE." if g.closed[n] else "Midnight! LEAVE."
                draw_text(img, x0 + 30, (y0 + y1 - 7) // 2, msg, (70, 70, 80))
            continue
        if i < len(c["choices"]):
            lab = c["choices"][i]
            tag, _, rest = lab.partition(": ")
            ty = (y0 + y1 - 7) // 2
            tag_col = (165, 65, 65) if trust_locked else TACTIC_COL[i]
            body_col = (95, 75, 80) if trust_locked else INK
            draw_text(img, x0 + 30, ty, tag, tag_col)
            draw_text(img, x0 + 30 + text_width(tag + ": "), ty, fit(rest, 270 - text_width(tag + ": "), 1)[0], body_col)


SHORT = {"barnaby": "Barnaby", "steve": "Steve", "alex": "Alex", "grim": "Grim", "normal_steve": "N.Steve"}
SPL = {"barnaby": "Barn.", "steve": "Steve", "alex": "Alex", "grim": "Grim", "normal_steve": "N.Stv"}
SHORTP = {"Library": "Library", "Tower": "Tower", "Smithy": "Smithy", "Tavern": "Tavern", "Square": "Square"}


def draw_clues(img, g, t):
    import game as GM
    import mystery as M
    img.paste((14, 14, 22), (0, 0, W, H))
    d = ImageDraw.Draw(img)
    _panel(img, 4, 4, 315, 156, (250, 250, 252))
    draw_text(img, 12, 9, "DETECTIVE NOTEBOOK", INK)
    ptxt = f"PANIC {g.panic}/{GM.MAX_PANIC}"
    pcol = (50, 130, 80) if g.panic == 0 else ((170, 110, 20) if g.panic < GM.MAX_PANIC else (190, 40, 40))
    draw_text(img, 130, 9, ptxt, pcol)
    clock = f"{g.phase} {g.left} LEFT"
    draw_text(img, 256 - text_width(clock), 9, clock, (120, 80, 40))
    if g.midnight:
        _small_button(img, (262, 4, 313, 20), "GIVE UP", False, (255, 210, 200))
    else:
        _small_button(img, (262, 4, 313, 20), "BACK", False)
    # table header
    y0 = 22
    draw_text(img, 12, y0, "WHO", (110, 110, 124))
    draw_text(img, 70, y0, "SAYS", (110, 110, 124))
    draw_text(img, 124, y0, "SAW", (110, 110, 124))
    d.line([(12, y0 + 9), (306, y0 + 9)], fill=(170, 170, 180))
    contra_names = set()
    for (w, s, p) in g.sightings():
        if s in g.known_claim and g.known_claim[s] != p:
            contra_names.add(s)
            contra_names.add(w)
    double_places = {p for p in M.PLACES if sum(1 for m in GM.NPCS if g.known_claim.get(m) == p) > 1}
    for i, n in enumerate(GM.NPCS):
        y = 34 + i * 12
        bad = n in contra_names and any(s == n and s in g.known_claim and g.known_claim[s] != p
                                        for (w, s, p) in g.sightings())
        dbl = (not bad) and (g.known_claim.get(n) in double_places)
        row_col = (180, 40, 40) if bad else ((175, 95, 20) if dbl else INK)
        draw_text(img, 12, y, SHORT[n], row_col)
        if n in g.known_claim:
            draw_text(img, 70, y, SHORTP[g.known_claim[n]], row_col)
        else:
            draw_text(img, 70, y, "?", GREY)
        if n in g.known_seen:
            who, p = g.known_seen[n]
            draw_text(img, 124, y, f"{SPL[who]} {M.AT[p]}", INK)
        else:
            draw_text(img, 124, y, "?", GREY)
        if n in g.glow_seen:
            draw_text(img, 232, y, "eyes!", (120, 60, 170))
        if g.closed[n]:
            draw_text(img, 262, y, "mute", (180, 60, 40))
        if n in g.defected_by:
            draw_text(img, 288, y, "def!", (195, 95, 25))
    y = 34 + 5 * 12 + 2
    d.line([(12, y), (306, y)], fill=(170, 170, 180))
    y += 4
    if g.omens_found:
        names = ", ".join(M.OMEN_NAME[o] for o in g.omens_found)
        s = fit(f"Omens ({names}): Herobrine was {M.AT[g.case.omen_place()]}", 294, 1)[0]
        draw_text(img, 12, y, s, (40, 90, 160))
    else:
        draw_text(img, 12, y, "Omens: inspect tunnel, tree, torch or pyramid", GREY)
    y += 12
    cons = g.contradictions()
    if cons:
        draw_text(img, 12, y, fit(cons[0].strip(), 294, 1)[0], (190, 40, 40))
        if len(cons) > 1:
            y += 11
            draw_text(img, 12, y, fit(cons[1].strip(), 294, 1)[0], (190, 40, 40))
    else:
        left = g.suspects_left()
        if len(left) < 5:
            s = "Still possible: " + ", ".join(SHORT[n] for n in left)
        else:
            s = "Trust cooperators, press suspects. Find the lie!"
        draw_text(img, 12, y, fit(s, 294, 1)[0], (90, 90, 104))
    if g.midnight:
        draw_text(img, 10, 159, "MIDNIGHT! ACCUSE:", (255, 130, 110))
    else:
        draw_text(img, 10, 159, "ACCUSE HEROBRINE:", (255, 226, 120))
    hints = ["Trust = 2 clues/risk", "Press = firm/+Panic", "Silly = screen/calm", "Omens are free"]
    for i, s in enumerate(hints):
        draw_text(img, 10, 172 + i * 12, s, (200, 206, 226))
    for i, n in enumerate(GM.NPCS):
        x0, y0, x1, y1 = GM.accuse_rect(i)
        pressed = g.pressed == f"accuse{i}"
        fill = (255, 236, 150) if pressed else (250, 250, 252)
        d.rectangle([x0, y0, x1, y1], fill=WHITE)
        d.rectangle([x0 + 1, y0 + 1, x1 - 1, y1 - 1], fill=fill)
        port = S.portrait(n, "NEUTRAL").resize((11, 11), Image.NEAREST)
        img.paste(port, (x0 + 2, y0 + 2))
        draw_text(img, x0 + 16, y0 + 3, GM.NAMES[n], INK)
        s = "ACCUSE"
        draw_text(img, x1 - text_width(s) - 4, y0 + 3, s, (180, 60, 40))


def draw_confirm(img, g, t):
    import game as GM
    draw_clues(img, g, t)
    d = ImageDraw.Draw(img)
    # Dim the notebook so its rows and ACCUSE buttons do not leak around the panel.
    img.paste((8, 8, 14), (0, 0, W, H))
    d = ImageDraw.Draw(img)
    n = g.accuse_sel
    _panel(img, 30, 60, 290, 176, (250, 250, 252))
    port = S.portrait(n, "SHOCKED")
    img.paste(port, (40, 66), port)
    d.rectangle([39, 65, 112, 138], outline=INK)
    draw_text(img, 122, 72, "Accuse", INK)
    draw_text(img, 122, 84, GM.NAMES[n] + "?", (180, 40, 40))
    for i, s in enumerate(["Are you sure?", "A wrong guess lets", "Herobrine win!"]):
        draw_text(img, 122, 100 + i * 10, s, INK)
    _small_button(img, (60, 146, 155, 168), "YES, ACCUSE", False, (255, 220, 200))
    _small_button(img, (165, 146, 260, 168), "NOT YET", False)


# Ending explanation block: text starts at x=14 and must end before the panel
# border at x=311, leaving a comfortable margin on both sides.
ENDING_TEXT_X = 14
ENDING_TEXT_W = 288
ENDING_TEXT_BOTTOM = 190


def draw_ending(img, g, t):
    import game as GM
    import mystery as M
    e = g.ending or {"accused": "steve", "win": False, "reason": "accuse", "left": 0,
                     "culprit": "steve", "lie": "Tower", "real": "Square", "steps": []}
    d = ImageDraw.Draw(img)
    img.paste((18, 22, 44), (0, 0, W, H))
    px = img.load()
    for i in range(30):
        x = (i * 53 + int(t * (6 + i % 4))) % W
        y = (i * 37 + int(t * (10 + i % 5))) % H
        if sum(px[x, y]) < 200:
            px[x, y] = (200, 210, 240)
    _panel(img, 6, 6, 313, 206, (250, 250, 252))
    if e["win"]:
        title, col = "CASE SOLVED!", (40, 140, 60)
    else:
        title, col = "HEROBRINE WINS!", (190, 40, 40)
    _big_text(img, title, W // 2, 12, col, 2, bg=(250, 250, 252))
    culprit = e["culprit"]
    if e["win"]:
        port = S.portrait(culprit, "SHOCKED", True)
    elif e["reason"] == "midnight":
        port = S.portrait(culprit, "HAPPY", False)
    else:
        port = S.portrait(e["accused"], "ANGRY")
    img.paste(port, (14, 36), port)
    d.rectangle([13, 35, 86, 108], outline=INK)
    x = 94
    L = []
    if e["win"]:
        L.append((f"It was {GM.NAMES[culprit]}!", INK))
        L.append((f"Turns left: {e['left']}", (120, 80, 40)))
    elif e["reason"] == "midnight":
        L.append(("Midnight! Too late.", INK))
        L.append(("Herobrine was", (120, 80, 40)))
        L.append((f"{GM.NAMES[culprit]}!", (190, 40, 40)))
    else:
        L.append((f"{GM.NAMES[e['accused']]} was innocent!", INK))
        L.append((f"Herobrine was {GM.NAMES[culprit]}!", (190, 40, 40)))
    if e.get("style"):
        L.append((f"Style: {e['style']}", (50, 95, 165)))
    if e.get("skeptic"):
        L.append((f"Skeptic: {GM.NAMES[e['skeptic']]}", (145, 90, 35)))
    for i, (s, cc) in enumerate(L):
        draw_text(img, x, 38 + i * 11, fit(s, 212, 1)[0], cc)
    # explanation block
    y = 114
    steps = e.get("steps") or []
    # Wrap (never truncate) so long villager names such as "Normal Steve" stay
    # fully inside the 320 px panel. Lines that already fit keep the old layout.
    block = []
    if e["win"]:
        for s in steps[:3]:
            block.extend((ln, INK) for ln in wrap(s, ENDING_TEXT_W))
        if block:
            block.append(None)  # small gap before the patch notes
        block.append(("Patch Notes: Removed Herobrine.", (150, 30, 30)))
    else:
        s = f"{GM.NAMES[culprit]} said '{M.AT[e['lie']]}'"
        block.extend((ln, INK) for ln in wrap(s, ENDING_TEXT_W))
        s = f"but was really {M.AT[e['real']]}. That was the lie!"
        block.extend((ln, INK) for ln in wrap(s, ENDING_TEXT_W))
        for s in steps[:2]:
            block.extend((ln, (90, 90, 104)) for ln in wrap(s, ENDING_TEXT_W))
    rows = sum(1 for b in block if b is not None)
    gaps = sum(1 for b in block if b is None)
    step_h = 11
    if rows * 11 + gaps * 3 > ENDING_TEXT_BOTTOM - y:
        step_h = 9  # tighten only if wrapped lines would reach the footer
    for b in block:
        if b is None:
            y += 3
            continue
        draw_text(img, ENDING_TEXT_X, y, b[0], b[1])
        y += step_h
    draw_text(img, 14, 192, f"Case #{e.get('seed', 0)} - PLAY AGAIN for a new mystery", GREY)
    _small_button(img, (100, 212, 220, 234), "PLAY AGAIN", False, (255, 236, 150))


def render(g):
    img = Image.new("RGB", (W, H), (0, 0, 0))
    t = time.time()
    with g.lock:
        m = g.mode
        if m == "title":
            draw_title(img, t)
        elif m == "overworld":
            draw_overworld(img, g, t)
        elif m == "inspect":
            draw_inspect(img, g, t)
        elif m == "dialogue":
            draw_dialogue(img, g, t)
        elif m == "clues":
            draw_clues(img, g, t)
        elif m == "confirm":
            draw_confirm(img, g, t)
        elif m == "ending":
            draw_ending(img, g, t)
    return img
