"""Representative GIF compatibility cases. Never read a provider response."""
import io
import os
import signal
import struct
import subprocess
import sys
import unittest
from pathlib import Path

from animations import build
from test_media import NATIVE, media
from PIL import Image


class Limits(unittest.TestCase):
    def test_matrix(self):
        for size, count, delay, opts, accept in (
            ((160,90),120,60,{},True),
            ((128,72),30,200,dict(partial=True,disposal=2),True),
            ((128,72),30,200,dict(partial=True,disposal=3),True),
            ((100,60),6,10000,dict(loop=None),True),
            ((128,72),121,160,{},False),
            ((100,60),30,40,{},False),
            ((100,60),3,10010,{},False),
            ((100,60),3,0,{},False),
            ((100,60),3,200,dict(loop=2),False),
            ((100,60),1,160,{},False),
            ((1921,480),2,160,{},False),
            ((640,1081),2,160,{},False),
            ((1920,1080),78,160,{},False),
        ):
            with self.subTest(size=size, count=count, delay=delay, options=opts):
                data = build(size,count,delay,**opts)
                with Image.open(io.BytesIO(data)) as gif:
                    self.assertEqual(gif.n_frames,count)
                if accept:
                    self.assertEqual(media.inspect_gif(data), (*size,(delay,)*count))
                    self.play(data,size,count)
                else:
                    with self.assertRaises(ValueError):
                        media.inspect_gif(data)

    def play(self, data, size, count):
        packet = struct.pack(">IHHH",len(data),*size,count)+data+b"+"*count
        run = subprocess.run(["/usr/bin/python3","-IB",NATIVE/"ww_decode.py",str(os.getpid())],
                             input=packet,capture_output=True,timeout=12)
        self.assertEqual(run.returncode,0)
        self.assertEqual(len(run.stdout),3*size[0]*size[1]*count)

    def test_exact_byte_ceiling(self):
        data = build((128,72),3)
        def padded(size):
            remaining = size-len(data)-3
            full, tail = divmod(remaining,256)
            self.assertNotEqual(tail,1)
            comment = b"!\xfe"
            comment += (b"\xff"+bytes(255))*full
            if tail:
                comment += bytes([tail-1])+bytes(tail-1)
            result = data[:-1]+comment+bytes(1)+b";"
            self.assertEqual(len(result),size)
            return result
        media.inspect_gif(padded(media.MAX_BYTES))
        with self.assertRaises(ValueError):
            media.inspect_gif(padded(media.MAX_BYTES+1))

    def test_decoder_default_deny(self):
        for forbidden in ('open("/dev/null","rb")','socket.socket()','os.fork()'):
            script = ('import sys,socket,os;sys.path.insert(0,sys.argv[1]);'
                      'import ww_decode;ww_decode.confine(os.getppid());'+forbidden)
            result = subprocess.run(["/usr/bin/python3","-IB","-c",script,str(NATIVE)],
                                    capture_output=True,timeout=5)
            self.assertEqual(result.returncode,-signal.SIGSYS)
