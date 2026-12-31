"""Deterministic synthetic GIF. No files, network, photos or third-party frames."""
from io import BytesIO
from math import sin, pi
from random import Random

from PIL import Image, ImageDraw, ImageFont

SIZE = (960, 540)
FRAMES = 36
DELAY = 160


def draw(i):
    w, h = SIZE
    image = Image.new("RGB", SIZE)
    pen = ImageDraw.Draw(image)
    for y in range(h):
        p = min(1, y / 310)
        pen.line((0, y, w, y), (int(74+175*p), int(136+89*p), int(175+21*p)))
    x = 100+21*i
    y = 196-123*sin(i*pi/(FRAMES-1))
    pen.ellipse((x-38, y-38, x+38, y+38), fill="#fff3ce")
    for start, top in [(30, 112), (330, 72), (694, 158)]:
        x = (start + 10*i) % 1100 - 70
        pen.rounded_rectangle((x, top, x+154, top+11), 6, fill="#e6f1ee")
        pen.rounded_rectangle((x+52, top-7, x+123, top+9), 8, fill="#e6f1ee")
    for x, y, width, color in [(720,136,394,"#799ab0"),(94,184,411,"#92adbf"),
                               (403,97,409,"#395e7b"),(973,203,350,"#61829d")]:
        pen.polygon([(x-width,415),(x,y),(x+width,415)],fill=color)
        pen.polygon([(x-width*.52,y+(415-y)*.52),(x,y),(x+width*.68,y+(415-y)*.68),
                     (x+84,y+131),(x+99,y+173),(x,y+78),(x-75,y+128),
                     (x-52,y+76)],fill="#f2f9f6")
        pen.polygon([(x,y),(x-14,y+49),(x+24,y+97),(x+8,y+91),(x+160,352),
                     (x+57,y+58)],fill="#bcd4e0")
    pen.polygon([(0,302),(441,395),(960,265),(960,540),(0,540)],fill="#ecf5f6")
    for row in range(3):
        rng = Random(43+row)
        edge = [(j, 310+80*row+int(49*sin(j/255+row))) for j in range(0,970,8)]
        tint = ["#547a8a","#265462","#122f3c"][row]
        pen.polygon(edge+[(960,h),(0,h)], fill=tint)
        for x,y in edge:
            high = rng.randrange(20,72+row*42)
            for step in range(3):
                r = high*(.095+.027*step)
                v = y-high+step*high*.24
                pen.polygon([(x-r,v+.55*high),(x,v),(x+r,v+.55*high)],fill=tint)
    # Dither the sky and ridges so the decoder sees more than a tiny repeated tile.
    rng = Random(991+i)
    for _ in range(49000):
        x,y = rng.randrange(w),rng.randrange(h)
        rgb = image.getpixel((x,y))
        delta = rng.choice((-12, 12, -24, 24))
        pen.point((x,y),tuple(max(0,min(c+delta,255)) for c in rgb))
    font = ImageFont.load_default(size=22)
    pen.rounded_rectangle((23,475,302,518), 9, fill="#0b2432")
    pen.text((39,483), f"SYNTHETIC    /    {i+1:02d}  OF  {FRAMES}", font=font, fill="#e3f4ef")
    for j in range(FRAMES):
        pen.rectangle((393+15*j,493,403+15*j,499), fill="#7cebc9" if j<=i else "#4d7784")
    return image.quantize(128)


def build():
    frames = [draw(i) for i in range(FRAMES)]
    still, loop = BytesIO(), BytesIO()
    frames[0].convert("RGB").save(still, format="JPEG", quality=91)
    frames[0].save(loop, format="GIF", save_all=True, append_images=frames[1:],
                   duration=DELAY, loop=0, optimize=False)
    return still.getvalue(), loop.getvalue()
