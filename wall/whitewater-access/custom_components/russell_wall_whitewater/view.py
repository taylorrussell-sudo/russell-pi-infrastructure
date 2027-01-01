"""Compile only reviewed Mountain HTTP entity pairs into pinned session-free views."""

import base64
import hashlib
import re

# Mountain d114cfc (0.6.0), 9d99190 (0.7.0), 55bc4b5 (0.7.1), 756b747 (0.7.2).
# Mountain e8d299a (0.8.0). Hash both HTTP entities before decoding.
SCRIPT_080 = "d60749ebab0872292db2911ab48fea29c8c9af60db73f40fa75d4805d7cf671f"
SCRIPT_072 = "edbd827902f886bcf9725f3144ac3978ee05d558c9e391cbdf94992fc7af00fb"
SCRIPT_071 = "24cb9637137bf1629202e0da062aaa7d04aa7ef90bd0c9333308bbfeec5ecb36"
SCRIPT_06 = "b9c1c41ce7d7ae169ea2ec92dadd4a22e8fdf7eb7d369c72976d19b4481f8b3f"
SCRIPT_07 = "abfe5889a4bd15d01f1c296ad7a7812a56470539e47db58ffc1612a1cd2fecb6"

# Exact transport blocks, including indentation but excluding the following LF.
NATIVE_07 = """  // Mountain transport v1 · begin
  const platform = {
    request(path, headers) {
      const refresh = path === 'refresh-now';
      return fetch(refresh ? '/v1/refresh' : path, {
        method: refresh ? 'POST' : 'GET',
        headers: refresh ? {'X-Mountain-Refresh': '1'} : headers,
        cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(5000),
      });
    },
    async graphic(path) {
      const response = await fetch(path, {cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(5000)});
      if (!response.ok) throw new Error('Graphic unavailable');
      return response.blob();
    },
  };
  // Mountain transport v1 · end"""
AUTHENTICATED_07 = r"""  const platform = {
    request: path => mountain.request(path),
    async graphic(path) {
      if (!/^\/v1\/backcountry\/sherpa\/[0-9]{1,11}\.png$/.test(path)) throw new Error('Invalid path');
      const image = new Image();
      try {
        await mountain.loadImage(image, path);
        const src = image.getAttribute('src') || '';
        const prefix = 'data:image/png;base64,';
        if (!src.startsWith(prefix) || src.length > 3333360) throw new Error('Invalid PNG');
        return new Blob([Uint8Array.from(atob(src.slice(prefix.length)), c => c.charCodeAt(0))], {type:'image/png'});
      } finally {
        mountain.clearImage(image);
      }
    },
  };"""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def once(s, old, new):
    if s.count(old) != 1:
        raise ValueError("Renderer contract changed")
    return s.replace(old, new)


def adapt_06(js):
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
    return js


def adapt_07(js):
    js = once(js, NATIVE_07, AUTHENTICATED_07)
    if "fetch(" in js:
        raise ValueError("Unexpected native request")
    return js


# (HTML, script) -> (adapter, webcams, complete template including ordered CSP)
RENDERERS = {
    ("b19f2820b8f4eebf7926983d8b07a3ff3fda5f3bfb4b1a8f46df89163e6c7890", SCRIPT_06): (
        adapt_06,
        False,
        "0bff58687a2537624d58e15acc67e7ba77a0861486759bce9ca03d63654356e6",
    ),
    ("47357c82e7dd8e402dcd658a5fae4f6fa9837db85cd2de1aeca6586c16fbc6ec", SCRIPT_06): (
        adapt_06,
        True,
        "308b789bb8e912db5328606fabe6ac41993a84767714497e0793d5723bfc14d5",
    ),
    ("526ddfeb248c7f76c11a653ddc91e5da52ff68b5ad4f036af73417f106bec44d", SCRIPT_07): (
        adapt_07,
        False,
        "57baf59a2a8f6cb77019f15b42d34db12412500b1adb11182b1ec6a3d0864252",
    ),
    ("ed58f79c99417e12fd886027ed34446fc344654f164dda8ad42dc24b0d35aad1", SCRIPT_07): (
        adapt_07,
        True,
        "c8fa84933df717f4db6c4d84a2aaffe6d584e4582cb9e9179b6e4eb66103888f",
    ),
    ("677214638f5dec7d2aa06cbd8d464ae61a0dea568c126420780e95a6221123a7", SCRIPT_071): (
        adapt_07,
        False,
        "671928f2047bfafd5e516906ec8b03e62f072fea29f4be41b5cdd7788bafd546",
    ),
    ("7610b8b66a28ae38bb958e3888e91841a2faa47d08c825dec99dabd3409cb1f4", SCRIPT_071): (
        adapt_07,
        True,
        "ea53fcbad8ce18bf6249d6925c3feb5010da569faa71aad0c79a95af3267497a",
    ),
    ("0db4724e65eb2c085fd12085232cb8adc2d9e72f76b7516a07c1dde7d7abb7fd", SCRIPT_072): (
        adapt_07,
        False,
        "edf4cac63f2b99cce4acf499791f99f7031bb2089afd908206c8288ea1957309",
    ),
    ("9b52bd49168b04335280f887c85593dd8e7ecd3b3ee40a57dd58a0506ba45072", SCRIPT_072): (
        adapt_07,
        True,
        "6c1c03599ce94a8928c9b97c9491654a081fbc672ed5dafa9684d769e3af1e55",
    ),
    ("8c4b4f86801b8c3239f4b1e01c5391e04e7be637af2f1edec695e28ff8a851ac", SCRIPT_080): (
        adapt_07,
        False,
        "484817a7af8fdf58d88b14a1f53b501d4ce888fc067d76e9b06c5455aa9cb106",
    ),
    ("212aac02bfa09424fb2e3c15de7e485e895a17abc76ee2804e1899e5f622f875", SCRIPT_080): (
        adapt_07,
        True,
        "aa7336a42a9f181d517ff4ec85a7f7580425f7a3ea8aac681c0087a0604c6c55",
    ),
}


# Only the reviewed, opted-in 0.7 and 0.8 renderers have this camera UI. Observe
# the existing copy dialog after Mountain handles the click. Never send a URL.
LAPSE_HOOK = """
  document.addEventListener('DOMContentLoaded', () => {
    const fallback = $('external-link-dialog');
    if (!liveResortStills || !fallback) return;
    const returning = resortCameras.findIndex(c => c.key === settings.returnCamera);
    if (returning >= 0 && ($('webcams').classList.contains('active') ||
                           $('overview').classList.contains('active'))) {
      dialogOrigin = $('webcams').classList.contains('active') ? galleryFrame : camhero;
      dialogCam = returning;
      cameraDialog.showModal();
      renderCameraDialog();
    }
    document.addEventListener('click', event => {
      if (!event.isTrusted || event.button !== 0 || !event.defaultPrevented || !fallback.open) return;
      const enlarged = cameraDialog.open;
      const gallery = $('webcams').classList.contains('active');
      if (!gallery && !$('overview').classList.contains('active')) return;
      const area = enlarged ? '#dialog-camera-links' : gallery ? '#gallery-history' : '#camlink';
      const link = event.target.closest(area + ' a');
      const camera = resortCameras[enlarged ? dialogCam : gallery ? galleryCam : cam];
      if (!link || !camera) return;
      const expected = resortImageHost + '/time-lapse/' + camera.key + '.gif';
      if (link.getAttribute('href') === expected && $('external-link-address').value === expected) {
        channel.port1.postMessage({op:'time-lapse', key:camera.key, enlarged});
      }
    });
    fallback.addEventListener('close', () => channel.port1.postMessage({op:'lapse-end'}));
    channel.port1.addEventListener('message', ({data}) => {
      if (data.op === 'lapse-cancel' && fallback.open) fallback.close();
    });
  });
"""


def compile_view(raw, javascript, bridge):
    renderer = RENDERERS.get((digest(raw), digest(javascript)))
    if renderer is None:
        raise ValueError("Unsupported Mountain release")
    adapt, webcams, expected = renderer
    page, js = raw.decode(), adapt(javascript.decode())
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
    for store, count in (("sessionStorage", 1), ("localStorage", 2)):
        if any(page.count(store + op) != count for op in (".getItem(", ".setItem(")):
            raise ValueError("Unexpected preference inventory")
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
    if webcams and adapt is adapt_07:
        marker = "  const channel = new MessageChannel();"
        bridge = once(bridge, marker, marker + LAPSE_HOOK)
        page = once(page, "<head>", '<head><meta name="mountain-time-lapse" content="1">')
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
    template = page.replace(
        "<head>",
        '<head><meta http-equiv="Content-Security-Policy" content="' + policy + '">',
        1,
    )
    if (
        template.count("@@MOUNTAIN_SESSION@@") != 1
        or digest(template.encode()) != expected
    ):
        raise ValueError("Unexpected Mountain template")
    return template
