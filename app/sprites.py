"""Hand-crafted pixel art for Oakwood (Tiny Town: The Herobrine Incident).

All art is authored as ASCII pixel maps (one character = one palette colour,
'.' = transparent) and rendered without smoothing, so every pixel is crisp.
"""
from PIL import Image

OUT = (28, 24, 32)

P = {
    ".": None,
    "K": OUT,
    "W": (255, 255, 255),
    "w": (222, 222, 214),
    # grass
    "G": (104, 168, 62),
    "g": (86, 146, 50),
    "H": (128, 190, 78),
    # dirt / path
    "P": (150, 110, 70),
    "p": (124, 88, 54),
    "q": (170, 130, 86),
    # oak wood
    "O": (162, 116, 64),
    "o": (124, 84, 44),
    "L": (190, 146, 86),
    "D": (92, 62, 32),
    "d": (62, 42, 22),
    # planks
    "B": (184, 140, 80),
    "b": (150, 108, 58),
    # cobblestone
    "C": (128, 128, 128),
    "c": (100, 100, 100),
    "X": (156, 156, 156),
    "x": (76, 76, 76),
    # stone bricks
    "S": (122, 122, 122),
    # leaves
    "F": (52, 110, 36),
    "f": (36, 82, 26),
    "E": (72, 136, 46),
    # redstone
    "R": (220, 40, 30),
    "r": (150, 20, 18),
    "Y": (255, 120, 60),
    # lights
    "A": (255, 214, 92),
    "a": (255, 240, 170),
    # sand
    "N": (222, 206, 140),
    "n": (192, 172, 106),
    "M": (160, 140, 84),
    # dark tunnel
    "Z": (18, 18, 22),
    "z": (40, 40, 48),
    # misc
    "U": (70, 170, 190),    # diamond / cyan
    "u": (40, 120, 140),
    "T": (0, 170, 170),     # steve cyan
    "t": (0, 130, 140),
    "V": (86, 140, 60),     # alex green
    "v": (60, 104, 42),
    "I": (200, 200, 206),   # iron
    "i": (150, 150, 158),
    "J": (104, 104, 112),
    "Q": (214, 50, 50),     # red / poppy
    "m": (70, 120, 50),     # moss / vines
    # skin
    "1": (236, 184, 140),   # steve/alex skin
    "2": (200, 146, 104),
    "3": (198, 140, 96),    # villager tan
    "4": (160, 104, 66),
    "5": (222, 150, 60),    # alex orange hair
    "6": (180, 110, 36),
    "7": (84, 54, 30),      # brown hair
    "8": (58, 38, 22),
    "9": (110, 70, 42),     # villager robe
    "0": (80, 50, 30),
    "e": (60, 40, 70),      # eyes (dark purple-ish)
}


def sprite(rows, pal=None, scale=1):
    pal = pal or P
    h = len(rows)
    w = max(len(r) for r in rows)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = img.load()
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            c = pal.get(ch)
            if c is not None:
                px[x, y] = tuple(c) + (255,)
    if scale != 1:
        img = img.resize((w * scale, h * scale), Image.NEAREST)
    return img


def blit(dst, src, x, y):
    dst.paste(src, (int(x), int(y)), src if src.mode == "RGBA" else None)


# ---------------------------------------------------------------- tiles
def _grass(variant=0):
    rows = [["G"] * 16 for _ in range(16)]
    dots = {
        0: [(2, 3, "g"), (3, 4, "g"), (11, 2, "H"), (6, 9, "g"), (7, 10, "g"), (13, 12, "H"), (1, 13, "g")],
        1: [(5, 1, "H"), (12, 5, "g"), (13, 6, "g"), (3, 8, "H"), (9, 12, "g"), (10, 13, "g"), (14, 14, "H")],
        2: [(8, 2, "g"), (1, 6, "H"), (14, 9, "g"), (5, 13, "H"), (11, 14, "g"), (9, 6, "g")],
        3: [(4, 5, "g"), (5, 5, "H"), (12, 11, "g"), (2, 10, "H")],
    }[variant]
    for x, y, c in dots:
        rows[y][x] = c
    # tiny flowers sometimes
    if variant == 3:
        rows[7][10] = "Q"
        rows[8][10] = "m"
    return ["".join(r) for r in rows]


GRASS_TILES = [sprite(_grass(i)) for i in range(4)]


def _path(variant=0):
    rows = []
    for y in range(16):
        row = []
        for x in range(16):
            c = "P"
            h = (x * 5 + y * 3 + variant * 7) % 11
            if h == 0:
                c = "p"
            elif h == 5:
                c = "q"
            row.append(c)
        rows.append("".join(row))
    return rows


PATH_TILES = [sprite(_path(0)), sprite(_path(1))]


def _cobble_path(variant=0):
    rows = []
    for y in range(16):
        row = []
        for x in range(16):
            bx, by = x // 4, y // 4
            lx, ly = x % 4, y % 4
            if lx == 0 or ly == 0:
                c = "c"
            elif (bx + by + variant) % 3 == 0 and lx == 1 and ly == 1:
                c = "X"
            else:
                c = "C"
            row.append(c)
        rows.append("".join(row))
    return rows


COBBLE_TILES = [sprite(_cobble_path(0)), sprite(_cobble_path(1))]

# ---------------------------------------------------------------- landmarks
DEAD_TREE = sprite([
    ".....KK.........",
    "..KK.KD.KK..K...",
    ".KD.KKD.KDK.DK..",
    ".KDK.KD.KD.KDK..",
    "..KDKKKDKKDKK...",
    "...KKDDDDDDK....",
    ".....KDDDDK.KK..",
    "......KDDK.KDK..",
    "......KDDKDKK...",
    "......KDDDDK....",
    "......KDoDK.....",
    "......KDoDK.....",
    "......KDoDK.....",
    ".....KDDDDDK....",
    "....KgDDDDDgK...",
    ".....KggggK.....",
])

OAK_TREE = sprite([
    "..KKKKKKKKKKKK..",
    ".KFFEFFEFFEFFFK.",
    ".KFEFFFFEFFFFFK.",
    ".KFFFFEFFFFEFFK.",
    ".KFFEFFFFFFFEFK.",
    "KFFEFFFFEFFFFEFK",
    "KFFFFEFFFFFEFFFK",
    "KFEFFFFFFFEFFFFK",
    "KfFFFEFFFFFEFFfK",
    ".KfFFFEFFFEFFfK.",
    ".KffFFFFFFfffK..",
    "..KKfffFfffKK...",
    ".....KDDDDK.....",
    ".....KDoDDK.....",
    ".....KDDDoK.....",
    ".....KDDDDK.....",
])

REDSTONE_TORCH = sprite([
    "................",
    "................",
    "................",
    "......KrK.......",
    ".....KRYRK......",
    ".....KRQYK......",
    ".....KrRRrK.....",
    "......KoK.......",
    "......KoK.......",
    "......KoK.......",
    "......KoK.......",
    "......KoK.......",
    "......KoK.......",
    "......KoK.......",
    ".....KgogK......",
    "................",
])

REDSTONE_TORCH_GLOW = sprite([
    "................",
    ".....KKKKK......",
    "....KrYYYrK.....",
    "...KrYYYYYRK....",
    "...KRYYWYYRK....",
    "...KRRYQYRRK....",
    "....KrRRRrK.....",
    ".....KKoKK......",
    "......KoK.......",
    "......KoK.......",
    "......KoK.......",
    "......KoK.......",
    "......KoK.......",
    "......KoK.......",
    ".....KgogK......",
    "................",
])

PYRAMID = sprite([
    "................",
    ".......KK.......",
    "......KNNK......",
    ".....KNNNNK.....",
    ".....KNnNNK.....",
    "....KNNNNNNK....",
    "...KNnNNNNNNK...",
    "...KNNNNNNnNNK..",
    "..KNNNNNNNNNNNK.",
    ".KNnNNNNNNNNnNNK",
    ".KNNNNNNnNNNNNNK",
    "KNNNNNNNNNNNNNNnK"[:16],
    "KnnnnnnnnnnnnnnK",
    "KMMMMMMMMMMMMMMK",
    ".KKKKKKKKKKKKKK.",
    "................",
])

FLOWER_RED = sprite([
    "................",
    "................",
    "................",
    "................",
    "......KKK.......",
    ".....KQYQK......",
    ".....KQQQK......",
    "......KmK.......",
    ".....KmKmK......",
    "......KmK.......",
    "......KmK.......",
    "................",
    "................",
    "................",
    "................",
    "................",
])

CRAFTING = sprite([
    "................",
    "................",
    "..KKKKKKKKKKKK..",
    "..KLLLLLLLLLLK..",
    "..KLoLoLoLoLoK..",
    "..KLLLLLLLLLLK..",
    "..KooooooooooK..",
    "..KoBBooooBBoK..",
    "..KoBBooooBBoK..",
    "..KooooooooooK..",
    "..KoBBooooBBoK..",
    "..KoBBooooBBoK..",
    "..KooooooooooK..",
    "..KKKKKKKKKKKK..",
    "................",
    "................",
])

CHEST = sprite([
    "................",
    "................",
    "..KKKKKKKKKKKK..",
    "..KLLLLLLLLLLK..",
    "..KLbbbbbbbbLK..",
    "..KbbbbbbbbbbK..",
    "..KKKKKKKKKKKK..",
    "..KbbbbXXbbbbK..",
    "..KbbbbXXbbbbK..",
    "..KbbbbbbbbbbK..",
    "..KbbbbbbbbbbK..",
    "..KbbbbbbbbbbK..",
    "..KKKKKKKKKKKK..",
    "................",
    "................",
    "................",
])

# ---------------------------------------------------------------- characters (16 wide x 20 tall)
def _steve(eyes="e", extra_head=None):
    base = [
        "................",
        "...KKKKKKKKKK...",
        "..K7777777777K..",
        "..K7777777777K..",
        "..K7711111177K..",
        "..K71ee11ee17K..",
        "..K7111111117K..",
        "..K7111441117K..",
        "..K7111771117K..",
        "...K11111111K...",
        "....KK1111KK....",
        "..KKTTTTTTTTKK..",
        ".K1KTTTTTTTTK1K.",
        ".K1KTTTTTTTTK1K.",
        ".K2KTTTTTTTTK2K.",
        ".KKKTTTTTTTTKKK.",
        "...K66666666K...".replace("6", "u"),
        "...KuuuKKuuuK...",
        "...KuuuKKuuuK...",
        "...KiiiKKiiiK...",
        "...KKKKKKKKKK...",
    ]
    return base


PLAYER = {
    "down": [sprite([
        "................",
        "...KKKKKKKKKK...",
        "..KQQQQQQQQQQK..",
        "..KQQQQQQQQQQK..",
        "..KQQ111111QQK..",
        "..K11ee11ee11K..",
        "..K1111111111K..",
        "..K1111KK1111K..",
        "...K11111111K...",
        "....KK1111KK....",
        "..KKVVVVVVVVKK..",
        ".K1KVVVVVVVVK1K.",
        ".K1KVVVWWVVVK1K.",
        ".K2KVVVVVVVVK2K.",
        ".KKKVVVVVVVVKKK.",
        "...K77777777K...",
        "...K777KK777K...",
        "...K777KK777K...",
        "...K777KK777K...",
        "...K888KK888K...",
        "...KKKKKKKKKK...",
    ]), sprite([
        "................",
        "...KKKKKKKKKK...",
        "..KQQQQQQQQQQK..",
        "..KQQQQQQQQQQK..",
        "..KQQ111111QQK..",
        "..K11ee11ee11K..",
        "..K1111111111K..",
        "..K1111KK1111K..",
        "...K11111111K...",
        "....KK1111KK....",
        "..KKVVVVVVVVKK..",
        ".K1KVVVVVVVVK1K.",
        ".K1KVVVWWVVVK1K.",
        ".K2KVVVVVVVVK2K.",
        ".KKKVVVVVVVVKKK.",
        "...K77777777K...",
        "...K777KK777K...",
        "..K777K..K777K..",
        "..K777K..K777K..",
        "..K888K..K888K..",
        "..KKKKK..KKKKK..",
    ])],
    "up": [sprite([
        "................",
        "...KKKKKKKKKK...",
        "..KQQQQQQQQQQK..",
        "..KQQQQQQQQQQK..",
        "..KQQQQQQQQQQK..",
        "..K7QQQQQQQQ7K..",
        "..K7777777777K..",
        "..K7777777777K..",
        "...K77777777K...",
        "....KK7777KK....",
        "..KKVVVVVVVVKK..",
        ".K1KVVVVVVVVK1K.",
        ".K1KVVVVVVVVK1K.",
        ".K2KVVVVVVVVK2K.",
        ".KKKVVVVVVVVKKK.",
        "...K77777777K...",
        "...K777KK777K...",
        "...K777KK777K...",
        "...K777KK777K...",
        "...K888KK888K...",
        "...KKKKKKKKKK...",
    ]), sprite([
        "................",
        "...KKKKKKKKKK...",
        "..KQQQQQQQQQQK..",
        "..KQQQQQQQQQQK..",
        "..KQQQQQQQQQQK..",
        "..K7QQQQQQQQ7K..",
        "..K7777777777K..",
        "..K7777777777K..",
        "...K77777777K...",
        "....KK7777KK....",
        "..KKVVVVVVVVKK..",
        ".K1KVVVVVVVVK1K.",
        ".K1KVVVVVVVVK1K.",
        ".K2KVVVVVVVVK2K.",
        ".KKKVVVVVVVVKKK.",
        "...K77777777K...",
        "...K777KK777K...",
        "..K777K..K777K..",
        "..K777K..K777K..",
        "..K888K..K888K..",
        "..KKKKK..KKKKK..",
    ])],
    "side": [sprite([
        "................",
        "....KKKKKKKKK...",
        "...KQQQQQQQQQK..",
        "...KQQQQQQQQQK..",
        "...KQQQ111111K..",
        "...K7711ee111K..",
        "...K771111111K..",
        "...K77111KK11K..",
        "....K1111111K...",
        ".....KK111KK....",
        "....KVVVVVVVK...",
        "....KVVVVVVV1K..",
        "....KVVVVVVV1K..",
        "....KVVVVVVV2K..",
        "....KVVVVVVVKK..",
        "....K7777777K...",
        "....K7777777K...",
        "....K7777777K...",
        "....K7777777K...",
        "....K8888888K...",
        "....KKKKKKKKK...",
    ]), sprite([
        "................",
        "....KKKKKKKKK...",
        "...KQQQQQQQQQK..",
        "...KQQQQQQQQQK..",
        "...KQQQ111111K..",
        "...K7711ee111K..",
        "...K771111111K..",
        "...K77111KK11K..",
        "....K1111111K...",
        ".....KK111KK....",
        "....KVVVVVVVK...",
        "....KVVVVVVV1K..",
        "....KVVVVVVV1K..",
        "....KVVVVVVV2K..",
        "....KVVVVVVVKK..",
        "....K7777777K...",
        "...K777KK777K...",
        "..K777K..K777K..",
        "..K777K..K777K..",
        "..K888K..K888K..",
        "..KKKKK..KKKKK..",
    ])],
}

NPC = {}

_STEVE_ROWS = [
    "................",
    "...KKKKKKKKKK...",
    "..K7777777777K..",
    "..K7777777777K..",
    "..K7711111177K..",
    "..K71ee11ee17K..",
    "..K1111111111K..",
    "..K1111441111K..",
    "..K1144444411K..",
    "...K11111111K...",
    "....KK1111KK....",
    "..KKTTTTTTTTKK..",
    ".K1KTTTTTTTTK1K.",
    ".K1KTTTTTTTTK1K.",
    ".K2KTTTTTTTTK2K.",
    ".KKKTTTTTTTTKKK.",
    "...KuuuuuuuuK...",
    "...KuuuKKuuuK...",
    "...KuuuKKuuuK...",
    "...KiiiKKiiiK...",
    "...KKKKKKKKKK...",
]
_STEVE_STEP = _STEVE_ROWS[:17] + [
    "..KuuuK..KuuuK..",
    "..KuuuK..KuuuK..",
    "..KiiiK..KiiiK..",
    "..KKKKK..KKKKK..",
]
NPC["steve"] = [sprite(_STEVE_ROWS), sprite(_STEVE_STEP)]

# Normal Steve: same, but wearing dark sunglasses
_NS_ROWS = list(_STEVE_ROWS)
_NS_ROWS[5] = "..K7KKKKKKKK7K.."
_NS_ROWS[6] = "..K1KKKKKKKK1K.."
NPC["normal_steve"] = [sprite(_NS_ROWS), sprite(_NS_ROWS[:17] + _STEVE_STEP[17:])]

NPC["alex"] = [sprite([
    "................",
    "...KKKKKKKKKK...",
    "..K5555555555K..",
    "..K5555555555K..",
    "..K5511111155K..",
    "..K51EE11EE15K..",
    "..K5111111115K..",
    ".K55111111115K..",
    ".K551111111155K.",
    ".K55K111111K55K.",
    ".K55KK1111KK55K.",
    ".KKKVVVVVVVVKKK.",
    ".K1KVVVVVVVVK1K.",
    ".K1KVVVVVVVVK1K.",
    ".K2KVVVVVVVVK2K.",
    ".KKKVVVVVVVVKKK.",
    "...KbbbbbbbbK...",
    "...KbbbKKbbbK...",
    "...KbbbKKbbbK...",
    "...K777K7777K...".replace("7777K", "K777K"),
    "...KKKKKKKKKK...",
]), sprite([
    "................",
    "...KKKKKKKKKK...",
    "..K5555555555K..",
    "..K5555555555K..",
    "..K5511111155K..",
    "..K51EE11EE15K..",
    "..K5111111115K..",
    ".K55111111115K..",
    ".K551111111155K.",
    ".K55K111111K55K.",
    ".K55KK1111KK55K.",
    ".KKKVVVVVVVVKKK.",
    ".K1KVVVVVVVVK1K.",
    ".K1KVVVVVVVVK1K.",
    ".K2KVVVVVVVVK2K.",
    ".KKKVVVVVVVVKKK.",
    "...KbbbbbbbbK...",
    "..KbbbK..KbbbK..",
    "..KbbbK..KbbbK..",
    "..K777K..K777K..",
    "..KKKKK..KKKKK..",
])]

NPC["barnaby"] = [sprite([
    "................",
    "....KKKKKKKK....",
    "...K99999999K...",
    "..K9999999999K..",
    "..K9933333399K..",
    "..K93EE33EE39K..",
    "..K9333333339K..",
    "..K9333KK3339K..",
    "..K933KKKK339K..",
    "..K9333KK3339K..",
    "...K93333339K...",
    "....KK3333KK....",
    "..KK99999999KK..",
    ".K3K99999999K3K.",
    ".K3K99999999K3K.",
    ".K4K99999999K4K.",
    ".KKK99999999KKK.",
    "...K99999999K...",
    "...K99999999K...",
    "...K999KK999K...",
    "...KKKKKKKKKK...",
]), sprite([
    "................",
    "....KKKKKKKK....",
    "...K99999999K...",
    "..K9999999999K..",
    "..K9933333399K..",
    "..K93EE33EE39K..",
    "..K9333333339K..",
    "..K9333KK3339K..",
    "..K933KKKK339K..",
    "..K9333KK3339K..",
    "...K93333339K...",
    "....KK3333KK....",
    "..KK99999999KK..",
    ".K3K99999999K3K.",
    ".K3K99999999K3K.",
    ".K4K99999999K4K.",
    ".KKK99999999KKK.",
    "...K99999999K...",
    "..K9999KK9999K..",
    "..K999K..K999K..",
    "..KKKKK..KKKKK..",
])]

NPC["grim"] = [sprite([
    "................",
    "................",
    "..KKKKKKKKKKKK..",
    "..KIIIIIIIIIIK..",
    "..KIIiIIIIiIIK..",
    "..KIIKKIIKKIIK..",
    "..KIIIIIIIiIIK..",
    "..KIIIKKKKIIIK..",
    "..KIiIIIIIIIIK..",
    "..KKKKKKKKKKKK..",
    "KKKKKKKKKKKKKKKK",
    "KIIIIIIImIIIIIIK",
    "KIiIIIImmmIIIiIK",
    "KIIIIIImmIIIIIIK",
    "KIIIIiIIIImIIIIK",
    "KKKKKIIIIIIKKKKK",
    "....KIIIIIIiK...",
    "...KIIIIKKIIIK..",
    "...KIIIK.KIIIK..",
    "...KIIIK.KIIiK..",
    "...KKKKK.KKKKK..",
]), sprite([
    "................",
    "................",
    "..KKKKKKKKKKKK..",
    "..KIIIIIIIIIIK..",
    "..KIIiIIIIiIIK..",
    "..KIIKKIIKKIIK..",
    "..KIIIIIIIiIIK..",
    "..KIIIKKKKIIIK..",
    "..KIiIIIIIIIIK..",
    "..KKKKKKKKKKKK..",
    "KKKKKKKKKKKKKKKK",
    "KIIIIIIImIIIIIIK",
    "KIiIIIImmmIIIiIK",
    "KIIIIIImmIIIIIIK",
    "KIIIIiIIIImIIIIK",
    "KKKKKIIIIIIKKKKK",
    "....KIIIIIIiK...",
    "...KIIIIKKIIIK..",
    "..KIIIK...KIIIK.",
    "..KIIIK...KIIiK.",
    "..KKKKK...KKKKK.",
])]

BUBBLE_TALK = sprite([
    ".KKKKKKK.",
    "KWWWWWWWK",
    "KWKeKeKWK",
    "KWWWWWWWK",
    ".KKKWWKK.",
    "...KWK...",
    "....K....",
])
BUBBLE_NEW = sprite([
    ".KKKKK.",
    "KWWWWWK",
    "KWQRQWK",
    "KWQRQWK",
    "KWQRQWK",
    "KWWWWWK",
    "KWQRQWK",
    ".KKWKK.",
    "..KWK..",
    "...K...",
])

# ---------------------------------------------------------------- portraits (36x36 -> 72x72)
EMOTIONS = ["NEUTRAL", "HAPPY", "SHOCKED", "ANGRY"]
BACKDROPS = {
    "NEUTRAL": ((250, 236, 206), (236, 216, 178)),
    "HAPPY": ((255, 226, 96), (250, 200, 60)),
    "SHOCKED": ((176, 214, 244), (130, 180, 226)),
    "ANGRY": ((214, 64, 60), (170, 36, 40)),
}

PORTRAIT_BASE = {}

PORTRAIT_BASE["steve"] = [
    "....................................",
    "....................................",
    "..........KKKKKKKKKKKKKKKK..........",
    ".........K7777777777777777K.........",
    ".........K7777777777777777K.........",
    ".........K7777777777777777K.........",
    ".........K7777777777777777K.........",
    ".........K7777777777777777K.........",
    ".........K7771111111111777K.........",
    ".........K7711111111111177K.........",
    ".........K7711111111111177K.........",
    ".........K7711111111111177K.........",
    ".........K7711111111111177K.........",
    ".........K7711111111111177K.........",
    ".........K7111111111111117K.........",
    ".........K7111111111111117K.........",
    ".........K7111111111111117K.........",
    ".........K7111111111111117K.........",
    ".........K7111114411111117K.........",
    ".........K7111144441111117K.........",
    ".........K7114444444411117K.........",
    ".........K7114444444411117K.........",
    ".........K7111444444411117K.........",
    "..........K71111111111117K..........",
    "..........K71111111111117K..........",
    "...........KK1111111111KK...........",
    ".............K11111111K.............",
    "..........KKKK11111111KKKK..........",
    "........KKTTTTKKKKKKKKTTTTKK........",
    ".......KTTTTTTTTTTTTTTTTTTTTK.......",
    "......KTTTTTTTTTTTTTTTTTTTTTTK......",
    ".....KTTTTTTTTTTTTTTTTTTTTTTTTK.....",
    ".....KTTTTTTTTTTTTTTTTTTTTTTTTK.....",
    "....KTTTTTTTTTTTTTTTTTTTTTTTTTTK....",
    "....KTTTTTTTTTTTTTTTTTTTTTTTTTTK....",
    "....KTTTTTTTTTTTTTTTTTTTTTTTTTTK....",
]
PORTRAIT_BASE["normal_steve"] = list(PORTRAIT_BASE["steve"])

PORTRAIT_BASE["alex"] = [
    "....................................",
    "....................................",
    "..........KKKKKKKKKKKKKKKK..........",
    ".........K5555555555555555K.........",
    ".........K5555555555555555K.........",
    ".........K5555555555555555K.........",
    ".........K5555555555555555K.........",
    "........K555555555555555555K........",
    "........K555511111111115555K........",
    "........K555111111111111555K........",
    "........K555111111111111555K........",
    "........K555111111111111555K........",
    "........K555111111111111555K........",
    "........K555111111111111555K........",
    "........K555111111111111555K........",
    "........K555111111111111555K........",
    "........K555111111111111555K........",
    "........K555111111111111555K........",
    "........K555111111111111555K........",
    "........K555111111111111555K........",
    "........K655111111111111556K........",
    "........K655111111111111556K........",
    "........K655111111111111556K........",
    "........K655.K11111111K.556K........",
    "........K655.K11111111K.556K........",
    "........K655..KK1111KK..556K........",
    "........K655....K11K....556K........",
    "........KKKKKKKK1111KKKKKKKK........",
    ".........KVVVVKKKKKKKKVVVVK.........",
    "........KVVVVVVVVVVVVVVVVVVK........",
    ".......KVVVVVVVVVVVVVVVVVVVVK.......",
    "......KVVVVVVVVVVVVVVVVVVVVVVK......",
    "......KVVVVVVVVVVVVVVVVVVVVVVK......",
    ".....KVVVVVVVVVVVVVVVVVVVVVVVVK.....",
    ".....KVVVVVVVVVVVVVVVVVVVVVVVVK.....",
    ".....KVVVVVVVVVVVVVVVVVVVVVVVVK.....",
]

PORTRAIT_BASE["barnaby"] = [
    "....................................",
    "....................................",
    "....................................",
    "...........KKKKKKKKKKKKKK...........",
    "..........K99999999999999K..........",
    ".........K9999999999999999K.........",
    ".........K9999999999999999K.........",
    ".........K9999999999999999K.........",
    ".........K9993333333333999K.........",
    ".........K9933333333333399K.........",
    ".........K9933333333333399K.........",
    ".........K9933333333333399K.........",
    ".........K9933333333333399K.........",
    ".........K9933333333333399K.........",
    ".........K9333333333333339K.........",
    ".........K9333333333333339K.........",
    ".........K9333333333333339K.........",
    ".........K933333KKKK333339K.........",
    ".........K93333K3333K33339K.........",
    ".........K93333K3333K33339K.........",
    ".........K93333K3333K33339K.........",
    ".........K93333K3443K33339K.........",
    ".........K93333K3443K33339K.........",
    ".........K93333KKKKKK33339K.........",
    "..........K9333K4444K3339K..........",
    "..........K93333KKKK33339K..........",
    "...........KK3333333333KK...........",
    "..........KKKK33333333KKKK..........",
    "........KK9999KKKKKKKK9999KK........",
    ".......K99999999999999999999K.......",
    "......K9999999999999999999999K......",
    ".....K999999999999999999999999K.....",
    ".....K999999999999999999999999K.....",
    "....K99999999999999999999999999K....",
    "....K99999999999999999999999999K....",
    "....K99999999999999999999999999K....",
]

PORTRAIT_BASE["grim"] = [
    "....................................",
    "....................................",
    "....................................",
    "........KKKKKKKKKKKKKKKKKKKK........",
    "........KIIIIIIIIIIIIIIIIIIK........",
    "........KIIIIIIIIIIIIIIIIIIK........",
    "........KIIIiIIIIIIIIIIiIIIK........",
    "........KIIIIIIIIIIIIIIIIIIK........",
    "........KIIIIIIIIIIIIIIIIIIK........",
    "........KIIIIIIIIIIIIIIIIIIK........",
    "........KIIIIIIIIIIIIIIIIIIK........",
    "........KIIIIIIIIIIIIIIIIIIK........",
    "........KIIIIIIIKKKKIIIIIIIK........",
    "........KIIIIIIIKiiIKIIIIIIK........",
    "........KIIIIIIIKiiIKIIIIIIK........",
    "........KIIIIIIIKiiIKIIIIIIK........",
    "........KIIIIIIIKKKKIIIIIIIK........",
    "........KIiIIIIIIIIIIIIIIIIK........",
    "........KIIIIIIIIIIIIIIIiIIK........",
    "........KIIIIIIIIIIIIIIIIIIK........",
    "........KKKKKKKKKKKKKKKKKKKK........",
    "....KKKKKKKKKKKKKKKKKKKKKKKKKKKK....",
    "...KIIIIIIIIIIIIIIIIIIIIIIIIIIIIK...",
    "...KIIIIIIIIIIIImIIIIIIIIIIIIIIIK...",
    "...KIIiIIIIIIIImmmIIIIIIIIIIIIiIK...",
    "...KIIIIIIIIIImmmmIIIIIIIIIIIIIIK...",
    "...KIIIIIIIIIIImmIIIIIIIIIIIIIIIK...",
    "...KIIIIIIIIIIIIIIIIIIIIImIIIIIIK...",
    "...KIIIIIiIIIIIIIIIIIIIImmmIIIIIK...",
    "...KIIIIIIIIIIIIIIIIIImmmmIIIIIIK...",
    "...KIIIIIIIIIIIIIIIIIIIImmIIIIIIK...",
    "...KIIIIIIiIIIIIIIIIIIIIIIIIIIIIK...",
    "...KIIIIIIIIIIIIIIIIIIIIIIIIiIIIK...",
    "...KIIIIIIIIIIIIIIIIIIIIIIIIIIIIK...",
    "...KKKKKKKKKKKKKKKKKKKKKKKKKKKKKK...",
    "....................................",
]

FACE = {
    "steve":        {"eyes": (13, 21, 13), "mouth": (18, 23), "brow_y": 11},
    "normal_steve": {"eyes": (13, 21, 13), "mouth": (18, 23), "brow_y": 11},
    "alex":         {"eyes": (13, 21, 13), "mouth": (18, 21), "brow_y": 11},
    "barnaby":      {"eyes": (12, 22, 13), "mouth": (18, 25), "brow_y": 11},
    "grim":         {"eyes": (12, 21, 8), "mouth": (18, 18), "brow_y": 6},
}


def _px(img, x, y, c):
    if 0 <= x < img.width and 0 <= y < img.height:
        img.load()[x, y] = tuple(c) + (255,)


def _rect(img, x0, y0, x1, y1, c):
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            _px(img, x, y, c)


EYE_DARK = (60, 40, 90)
GLOW = (255, 255, 255)


GLOW_OVERRIDE = {}  # (npc, emotion) -> True when that villager is Herobrine and rattled


def _draw_eyes(img, npc, emotion):
    f = FACE[npc]
    lx, rx, ey = f["eyes"]
    if npc == "grim":
        if GLOW_OVERRIDE.get((npc, emotion)):
            for ex in (lx, rx):
                _rect(img, ex - 1, ey - 1, ex + 2, ey + 2, (150, 190, 230))
                _rect(img, ex, ey, ex + 1, ey + 1, GLOW)
            return
        # golem eyes: two dark square sockets; emotion changes them
        for ex in (lx, rx):
            if emotion == "HAPPY":
                for i in range(3):
                    _px(img, ex + i, ey + 1 - (1 if i == 1 else 0), OUT)
            elif emotion == "SHOCKED":
                _rect(img, ex - 1, ey - 1, ex + 2, ey + 2, OUT)
                _rect(img, ex, ey, ex + 1, ey + 1, (230, 230, 240))
            elif emotion == "ANGRY":
                _rect(img, ex - 1, ey, ex + 2, ey + 1, OUT)
            else:
                _rect(img, ex, ey, ex + 1, ey + 1, OUT)
        by = f["brow_y"]
        if emotion == "ANGRY":
            for i in range(4):
                _px(img, lx - 1 + i, by + i - 1, OUT)
                _px(img, rx + 2 - i, by + i - 1, OUT)
        elif emotion == "SHOCKED":
            for i in range(4):
                _px(img, lx - 1 + i, by - 2, OUT)
                _px(img, rx - 1 + i, by - 2, OUT)
        return

    sunglasses = npc == "normal_steve" and emotion in ("NEUTRAL", "HAPPY")
    # v3: any villager can be Herobrine, so eyes glow only when the game says so
    glowing = False
    if GLOW_OVERRIDE.get((npc, emotion)):
        glowing = True
        sunglasses = False
    for ex in (lx, rx):
        if sunglasses:
            continue
        if emotion == "NEUTRAL":
            _rect(img, ex, ey, ex + 1, ey + 1, GLOW if glowing else EYE_DARK)
            _px(img, ex, ey, (255, 255, 255))
        elif emotion == "HAPPY":
            _px(img, ex - 1, ey + 1, EYE_DARK)
            _px(img, ex, ey, EYE_DARK)
            _px(img, ex + 1, ey, EYE_DARK)
            _px(img, ex + 2, ey + 1, EYE_DARK)
        elif emotion == "SHOCKED":
            _rect(img, ex - 1, ey - 1, ex + 2, ey + 2, OUT)
            _rect(img, ex, ey, ex + 1, ey + 1, GLOW)
            if not glowing:
                _px(img, ex, ey, EYE_DARK)
                _px(img, ex + 1, ey + 1, EYE_DARK)
        elif emotion == "ANGRY":
            _rect(img, ex - 1, ey, ex + 2, ey + 1, GLOW if glowing else EYE_DARK)
    if sunglasses:
        # dark shades across both eyes
        _rect(img, lx - 2, ey - 1, rx + 3, ey + 2, (20, 20, 26))
        _rect(img, lx - 1, ey, lx, ey, (90, 90, 110))
        _rect(img, rx, ey, rx + 1, ey, (90, 90, 110))
        _px(img, lx + 2, ey, (20, 20, 26))
        if emotion == "HAPPY":
            pass
    if glowing:
        # glow halo around white eyes
        halo = (200, 230, 255)
        for ex in (lx, rx):
            for dx, dy in ((-2, 0), (3, 0), (0, -2), (1, -2), (-2, 1), (3, 1), (0, 3), (1, 3)):
                _px(img, ex + dx, ey + dy, halo)
    # brows (not for sunglasses)
    by = f["brow_y"]
    brow = (70, 44, 24) if npc != "alex" else (150, 90, 30)
    if npc == "barnaby":
        brow = (120, 80, 50)
    if sunglasses:
        return
    if emotion == "ANGRY":
        for i in range(4):
            _px(img, lx - 1 + i, by - 1 + i, brow)
            _px(img, rx + 2 - i, by - 1 + i, brow)
    elif emotion == "SHOCKED":
        for i in range(4):
            _px(img, lx - 1 + i, by - 2, brow)
            _px(img, rx - 1 + i, by - 2, brow)
    elif emotion == "HAPPY":
        for i in range(3):
            _px(img, lx + i, by, brow)
            _px(img, rx + i, by, brow)
    else:
        for i in range(3):
            _px(img, lx + i, by + 1, brow)
            _px(img, rx + i, by + 1, brow)


def _draw_mouth(img, npc, emotion):
    mx, my = FACE[npc]["mouth"]
    if npc == "barnaby":
        return  # villager mouth hidden under the big nose
    if npc == "grim":
        if emotion == "HAPPY":
            for xx in range(mx - 2, mx + 3):
                _px(img, xx, my + 1, OUT)
            _px(img, mx - 3, my, OUT); _px(img, mx + 3, my, OUT)
        elif emotion == "SHOCKED":
            _rect(img, mx - 1, my, mx + 1, my + 2, OUT)
        elif emotion == "ANGRY":
            for xx in range(mx - 3, mx + 4):
                _px(img, xx, my + 1, OUT)
        else:
            for xx in range(mx - 2, mx + 3):
                _px(img, xx, my, OUT)
        return
    if emotion == "NEUTRAL":
        for xx in range(mx - 2, mx + 3):
            _px(img, xx, my + 1, OUT)
    elif emotion == "HAPPY":
        for xx in range(mx - 3, mx + 4):
            _px(img, xx, my, OUT)
        for xx in range(mx - 2, mx + 3):
            _px(img, xx, my + 1, (255, 255, 255))
        for xx in range(mx - 1, mx + 2):
            _px(img, xx, my + 2, (170, 60, 60))
        _px(img, mx - 4, my - 1, OUT)
        _px(img, mx + 4, my - 1, OUT)
    elif emotion == "SHOCKED":
        _rect(img, mx - 1, my - 1, mx + 1, my + 2, OUT)
        _px(img, mx, my, (120, 40, 50)); _px(img, mx, my + 1, (120, 40, 50))
    elif emotion == "ANGRY":
        for xx in range(mx - 3, mx + 4):
            _px(img, xx, my + 1, OUT)
        _px(img, mx - 4, my + 2, OUT)
        _px(img, mx + 4, my + 2, OUT)
        for xx in range(mx - 2, mx + 3):
            _px(img, xx, my, (255, 255, 255))


def _extras(img, npc, emotion):
    if emotion == "HAPPY":
        for sx, sy in ((3, 5), (31, 8), (4, 24)):
            _px(img, sx, sy, (255, 255, 255))
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                _px(img, sx + dx, sy + dy, (255, 250, 200))
    elif emotion == "SHOCKED":
        sx, sy = 30, 9
        _px(img, sx, sy, (255, 255, 255))
        _rect(img, sx - 1, sy + 1, sx + 1, sy + 3, (90, 160, 230))
        _px(img, sx, sy + 1, (200, 230, 255))
        _rect(img, sx - 1, sy + 4, sx + 1, sy + 4, (90, 160, 230))
        _px(img, sx, sy + 5, (90, 160, 230))
    elif emotion == "ANGRY":
        vx, vy = 28, 3
        c = (90, 10, 20)
        for dx, dy in ((1, 0), (3, 0), (0, 1), (2, 1), (4, 1), (1, 2), (3, 2), (0, 3), (2, 3), (4, 3), (1, 4), (3, 4)):
            _px(img, vx + dx, vy + dy, c)
    if npc == "grim":
        # tiny red poppy on the shoulder
        _rect(img, 27, 23, 29, 24, (220, 40, 40))
        _px(img, 28, 23, (255, 140, 90))
        _px(img, 28, 25, (60, 110, 40)); _px(img, 28, 26, (60, 110, 40))


_PORTRAIT_CACHE = {}


def portrait(npc, emotion, glow=False):
    if glow and emotion in ("SHOCKED", "ANGRY"):
        GLOW_OVERRIDE[(npc, emotion)] = True
        try:
            return _portrait(npc, emotion, True)
        finally:
            GLOW_OVERRIDE.pop((npc, emotion), None)
    return _portrait(npc, emotion, False)


def _portrait(npc, emotion, glow=False):
    key = (npc, emotion, glow)
    if key in _PORTRAIT_CACHE:
        return _PORTRAIT_CACHE[key]
    base = sprite(PORTRAIT_BASE[npc])
    img = Image.new("RGBA", (36, 36), (0, 0, 0, 0))
    bg, bg2 = BACKDROPS[emotion]
    px = img.load()
    for y in range(36):
        for x in range(36):
            px[x, y] = tuple(bg2 if (x + y) % 8 < 2 else bg) + (255,)
    img.alpha_composite(base)
    _draw_eyes(img, npc, emotion)
    _draw_mouth(img, npc, emotion)
    _extras(img, npc, emotion)
    out = img.resize((72, 72), Image.NEAREST)
    _PORTRAIT_CACHE[key] = out
    return out


def herobrine_silhouette(scale=1):
    """Dark Steve-like silhouette with glowing white eyes for the title screen."""
    rows = [
        ".....KKKKKKKKKK.....",
        "....KKKKKKKKKKKK....",
        "....KKKKKKKKKKKK....",
        "....KKKKKKKKKKKK....",
        "....KKWWKKKKWWKK....",
        "....KKWWKKKKWWKK....",
        "....KKKKKKKKKKKK....",
        "....KKKKKKKKKKKK....",
        ".....KKKKKKKKKK.....",
        "..KKKKKKKKKKKKKKKK..",
        ".KKKKKKKKKKKKKKKKKK.",
        ".KKKKKKKKKKKKKKKKKK.",
        ".KKKK.KKKKKKKK.KKKK.",
        ".KKKK.KKKKKKKK.KKKK.",
        "......KKKKKKKKKK....",
        "......KKKKK.KKKK....",
        "......KKKKK.KKKK....",
        "......KKKKK.KKKK....",
        ".....KKKKKK.KKKKK...",
    ]
    pal = {".": None, "K": (10, 10, 16), "W": (255, 255, 255)}
    return sprite(rows, pal, scale)
