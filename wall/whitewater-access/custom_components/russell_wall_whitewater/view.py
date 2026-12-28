"""Compile only the two v0.6.0 live documents and their verified dashboard script."""

import base64
import hashlib
import re

PAGES = {
    "b19f2820b8f4eebf7926983d8b07a3ff3fda5f3bfb4b1a8f46df89163e6c7890": False,
    "47357c82e7dd8e402dcd658a5fae4f6fa9837db85cd2de1aeca6586c16fbc6ec": True,
}
SCRIPT = "b9c1c41ce7d7ae169ea2ec92dadd4a22e8fdf7eb7d369c72976d19b4481f8b3f"


def once(s, old, new):
    if s.count(old) != 1:
        raise ValueError("Renderer contract changed")
    return s.replace(old, new)


def compile_view(raw, javascript, bridge):
    webcams = PAGES.get(hashlib.sha256(raw).hexdigest())
    if webcams is None or hashlib.sha256(javascript).hexdigest() != SCRIPT:
        raise ValueError("Unsupported Mountain release")
    page, js = raw.decode(), javascript.decode()
    js = once(
        js,
        "await fetch(path, {headers, cache: 'no-store', signal: AbortSignal.timeout(5000)})",
        "await mountain.request(path)",
    )
    js = once(
        js,
        """await fetch('/v1/refresh', {
        method: 'POST', headers: {'X-Mountain-Refresh': '1'}, signal: AbortSignal.timeout(5000),
      })""",
        "await mountain.request('refresh-now')",
    )
    js = once(js, "sherpaImage.getAttribute('src')", "mountain.imageKey(sherpaImage)")
    js = once(
        js, "sherpaImage.removeAttribute('src');", "mountain.clearImage(sherpaImage);"
    )
    js = once(
        js,
        "sherpaImage.src = graphic.image;",
        "mountain.loadImage(sherpaImage, graphic.image);",
    )
    page = once(
        page,
        "const homeOrigin = 'http://127.0.0.1:8123';",
        "const homeOrigin = mountain.parentOrigin;",
    )
    page = once(
        page, "new URLSearchParams(location.hash.slice(1)).get('dock-clearance')", "'0'"
    )
    page = once(
        page,
        "if (image.hasAttribute('src')) image.removeAttribute('src');",
        "mountain.clearImage(image);",
    )
    page = once(
        page, "path !== image.getAttribute('src')", "path !== mountain.imageKey(image)"
    )
    page = once(page, "image.src = path;", "mountain.loadImage(image, path);")
    # The sandbox has no origin storage. Preserve only known UI selections and
    # the original per-camera cooldown clocks across recreation of the frame.
    for store in ("sessionStorage", "localStorage"):
        page = page.replace(store + ".getItem(", "mountain.get(").replace(
            store + ".setItem(", "mountain.set("
        )
    page = once(
        page,
        "function show(tab) {",
        "function show(tab) {\n  mountain.set('tab', tab);",
    )
    js += "\nif (document.querySelector('[data-tab=\"' + mountain.savedTab() + '\"]')) show(mountain.savedTab());"
    page = once(
        page, '<script src="/dashboard.js"></script>', "<script>" + js + "</script>"
    )
    page = once(
        page,
        "<head>",
        '<head><meta name="mountain-session" content="@@MOUNTAIN_SESSION@@">',
    )
    page = page.replace("<script>", "<script>" + bridge + "</script><script>", 1)
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    if len(scripts) != 5:
        raise ValueError("Unexpected script inventory")
    hashes = " ".join(
        "'sha256-"
        + base64.b64encode(hashlib.sha256(x.encode()).digest()).decode()
        + "'"
        for x in scripts
    )
    camera = " https://webcams.skiwhitewater.com/webcams/" if webcams else ""
    policy = (
        "default-src 'none'; script-src "
        + hashes
        + "; style-src 'unsafe-inline'; "
        + "img-src data:"
        + camera
        + "; connect-src "
        + (camera.strip() or "'none'")
        + "; base-uri 'none'; form-action 'none'; object-src 'none'"
    )
    return page.replace(
        "<head>",
        '<head><meta http-equiv="Content-Security-Policy" content="' + policy + '">',
        1,
    )
