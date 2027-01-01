"""A one-resource HTTPS client for the dedicated top-level image viewer."""
import http.client
import ipaddress
import re
import socket
import ssl
import struct
import threading

HOST = "webcams.skiwhitewater.com"
CAMERAS = {
    "lodge": "Lodge", "summit": "Summit", "raven": "Raven",
    "glory": "Glory", "weatherstick": "Snow Plot",
}
DESTINATIONS = {k: "https://" + HOST + "/webcams/time-lapse/" + k + ".gif" for k in CAMERAS}
MAX_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 1920 * 1080
MAX_FRAMES = 120


def require(ok):
    if not ok:
        raise ValueError()


def check_address(address):
    ip = ipaddress.ip_address(address)
    require(ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_loopback
                                 or ip.is_link_local or ip.is_unspecified))
    if ip.version == 6:
        require(not (ip.ipv4_mapped or ip.sixtofour or ip.teredo or ip.is_site_local)
                and ip in ipaddress.ip_network("2000::/3"))


class Direct(http.client.HTTPSConnection):
    def expire(self):
        # Socket timeout alone cannot bound a trickling response.
        self.expired.set()
        sock = getattr(self, "transport", None)
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def connect(self):
        # Resolve once. No proxy, fallback connect, second lookup or redirect handler.
        require(self.host == HOST and self.port == 443 and self.sock is None)
        answers = socket.getaddrinfo(HOST, 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
        require(answers)
        for family, _, _, _, addr in answers:
            require(family in (socket.AF_INET, socket.AF_INET6) and addr[1] == 443)
            check_address(addr[0])
        family, kind, proto, _, addr = answers[0]
        require(not self.expired.is_set())
        with socket.socket(family, kind, proto) as sock:
            self.transport = sock
            sock.settimeout(self.timeout)
            sock.connect(addr)
            require(not self.expired.is_set())
            self.sock = self._context.wrap_socket(sock, server_hostname=HOST, do_handshake_on_connect=False)
            self.transport = self.sock
            require(not self.expired.is_set())
            self.sock.do_handshake()


def download(key, url):
    require(key in DESTINATIONS and url == DESTINATIONS[key])
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    connection = Direct(HOST, timeout=6, context=context)
    connection.expired = threading.Event()
    deadline = threading.Timer(10, connection.expire)
    deadline.daemon = True
    deadline.start()
    try:
        connection.request("GET", DESTINATIONS[key].removeprefix("https://" + HOST),
                           headers={"Accept": "image/gif", "Connection": "close",
                                    "Cache-Control": "no-store"})
        with connection.getresponse() as response:
            require(response.status == 200 and not response.headers.defects)
            h = response.headers
            require(h.get_all("Content-Type") == ["image/gif"])
            require(h.get_all("Content-Disposition", ["inline"]) == ["inline"])
            for field in ("Location", "Refresh", "Content-Range", "Content-Encoding",
                          "Transfer-Encoding", "WWW-Authenticate", "Proxy-Authenticate", "Upgrade"):
                require(field not in h)
            lengths = h.get_all("Content-Length", [])
            require(len(lengths) == 1 and re.fullmatch("[1-9][0-9]{0,6}", lengths[0]))
            size = int(lengths[0])
            require(32 <= size <= MAX_BYTES)
            data = response.read()
            require(len(data) == size and not connection.expired.is_set())
            return data
    finally:
        deadline.cancel()
        connection.close()


def inspect_gif(data):
    """Check the GIF envelope and bound work before invoking the isolated decoder."""
    require(32 <= len(data) <= MAX_BYTES and data[:6] in (b"GIF87a", b"GIF89a"))
    width, height, packed = struct.unpack_from("<HHB", data, 6)
    require(0 < width <= 1920 and 0 < height <= 1080 and width * height <= MAX_PIXELS)
    require(data[12] in (0, 49))  # unspecified or square pixels
    pos = 13
    delays = []
    delay = None
    loop = False

    def take(count):
        nonlocal pos
        pos += count
        require(pos <= len(data))
        return data[pos-count:pos]

    def palette(flags):
        if flags & 128:
            take(6 << (flags & 7))

    def blocks():
        count = 0
        while size := take(1)[0]:
            count += 1
            require(count <= 32768)
            take(size)
        require(count)

    palette(packed)
    while True:
        tag = take(1)
        if tag == b";":
            require(pos == len(data) and delay is None and 2 <= len(delays) <= MAX_FRAMES)
            return width, height, tuple(delays)
        if tag == b"!":
            ext = take(1)
            if ext == b"\xf9":
                block = take(6)
                require(delay is None and block[0] == 4 and block[-1] == 0)
                require(block[1] & 0xe2 == 0 and ((block[1] >> 2) & 7) <= 3)
                delay = int.from_bytes(block[2:4], "little") * 10
                require(60 <= delay <= 10000)
            elif ext == b"\xff":
                require(not loop and not delays and take(12) == b"\x0bNETSCAPE2.0")
                require(take(5) == b"\x03\x01\x00\x00\x00")
                loop = True
            elif ext == b"\xfe":
                blocks()
            else:
                raise ValueError()
            continue
        require(tag == b"," and delay is not None)
        left, top, w, h, flags = struct.unpack("<HHHHB", take(9))
        require(0 < w <= width-left and 0 < h <= height-top and not flags & 0x18)
        require((packed | flags) & 128)
        palette(flags)
        require(2 <= take(1)[0] <= 8)
        blocks()
        delays.append(delay)
        require(len(delays) <= MAX_FRAMES and width * height * len(delays) <= 160_000_000)
        delay = None
