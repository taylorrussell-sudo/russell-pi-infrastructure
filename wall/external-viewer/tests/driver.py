"""Input and captures for an empty disposable X11 display only."""
import ctypes as ct
import os
import time

from PIL import ImageGrab


class Display:
    def __init__(self):
        assert os.environ.get("WW_DISPOSABLE_DISPLAY") == os.environ["DISPLAY"]
        self.x = ct.CDLL("libX11.so.6")
        self.xt = ct.CDLL("libXtst.so.6")
        self.x.XOpenDisplay.restype = ct.c_void_p
        self.d = ct.c_void_p(self.x.XOpenDisplay(None))
        assert self.d and self.grab().size == (1920, 1080)

    def grab(self):
        return ImageGrab.grab(xdisplay=os.environ["DISPLAY"])

    def flush(self):
        self.x.XFlush(self.d)
        time.sleep(.05)

    def click(self, x, y):
        self.xt.XTestFakeMotionEvent(self.d, -1, x, y, 0)
        self.flush()
        for state in (1, 0):
            self.xt.XTestFakeButtonEvent(self.d, 1, state, 0)
        self.flush()

    def key(self, key):
        code = self.x.XKeysymToKeycode(self.d, self.x.XStringToKeysym(key.encode()))
        assert code
        for state in (1, 0):
            self.xt.XTestFakeKeyEvent(self.d, code, state, 0)
        self.flush()
