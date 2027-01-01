"""In-memory camera workloads, with palette motion and changed regions."""
import io
from PIL import Image, ImageDraw


def build(size=(1280,720), count=90, delay=120, *, disposal=1, loop=0, partial=False):
    w,h = size
    background = Image.new("P", size)
    background.putpalette(bytes(v for i in range(256) for v in (i//2, min(255, 45+i), min(255, 85+i))))
    pen = ImageDraw.Draw(background)
    for row in range(h):
        pen.line((0,row,w,row), fill=24+int(150*row/h))
    for i in (1,2,3):
        x = i*w//4
        pen.polygon([(x-w//3,h),(x,h//(i+2)),(x+w//3,h)], fill=20*i)
    pen.rectangle((0,3*h//4,w,h), fill=200)

    def frame(i):
        img = background.copy()
        d = ImageDraw.Draw(img)
        if not partial:
            d.point((0,0),fill=i%2)
            d.point((w-1,h-1),fill=i%2)
        x = int((w-80)*i/max(1,count-1))
        d.ellipse((x,45,x+56,101),fill=250)
        return img

    out = io.BytesIO()
    opts = {} if loop is None else dict(loop=loop)
    frame(0).save(out, format="GIF", save_all=True, duration=delay, optimize=False,
                  append_images=(frame(i) for i in range(1,count)),
                  comment=b"Synthetic camera motion", disposal=disposal, **opts)
    return out.getvalue()
