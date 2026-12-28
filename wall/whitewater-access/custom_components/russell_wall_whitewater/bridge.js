// Inside the opaque-origin Mountain frame. Only a private MessagePort carries results.
const mountain = (() => {
  const settings = JSON.parse(decodeURIComponent(document.querySelector('meta[name="mountain-session"]').content));
  const channel = new MessageChannel();
  const waiting = new Map();
  const pendingImages = new Map();
  const displayed = new WeakMap();
  const prefs = new Map(settings.preferences);
  let serial = 0;
  channel.port1.onmessage = ({data}) => {
    const resolve = waiting.get(data.id);
    if (!resolve) return;
    waiting.delete(data.id);
    resolve(data);
  };
  parent.postMessage({type:'mountain-connect', nonce:settings.nonce}, settings.origin, [channel.port2]);
  function send(op, key) {
    const id = ++serial;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => { waiting.delete(id); reject(new Error('Mountain timed out')); }, 12000);
      waiting.set(id, reply => {
        clearTimeout(timer);
        if (reply.error) reject(new Error('Mountain unavailable')); else resolve(reply.result);
      });
      channel.port1.postMessage({id, op, key});
    });
  }
  const operations = new Map([
    ['/v1/weather','weather'], ['/v1/refresh','refresh_status'], ['refresh-now','refresh'],
    ['/v1/backcountry/bulletin','bulletin'], ['/v1/backcountry/sherpa','sherpa'],
  ]);
  function clearImage(img) {
    displayed.delete(img);
    img.removeAttribute('src');
  }
  async function loadImage(img, path) {
    clearImage(img);
    displayed.set(img, path);
    let job = pendingImages.get(path);
    if (!job) {
      job = send('image', path).finally(() => pendingImages.delete(path));
      pendingImages.set(path, job);
    }
    try {
      const {mime, data} = await job;
      if (displayed.get(img) === path) img.src = 'data:' + mime + ';base64,' + data;
    } catch {
      if (displayed.get(img) === path) {
        clearImage(img);
        img.dispatchEvent(new Event('error'));
      }
    }
  }
  return {
    parentOrigin:settings.origin, clearImage, loadImage, imageKey:img=>displayed.get(img),
    get:key=>prefs.get(key) ?? null,
    set(key, value) {
      prefs.set(key, String(value));
      channel.port1.postMessage({op:'preference', key, value:String(value)});
    },
    savedTab:()=>['overview','forecast','webcams','avalanche','sources'].includes(prefs.get('tab')) ? prefs.get('tab') : 'overview',
    async request(path) {
      const op = operations.get(path);
      if (!op) throw new Error('Unknown Mountain operation');
      const {status, body} = await send(op);
      return {ok:status >= 200 && status < 300, status, json:async()=>body};
    },
  };
})();
