const {test} = require("node:test");
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const vm = require("node:vm");
const {execFileSync} = require("node:child_process");
const path = require("node:path");
const parent = "http://127.0.0.1:8123/synthetic/mountain";
const child = "https://edge.example/mountain/";
const config = JSON.stringify({parent,child,host:"example.viewer"});
const channel = "whitewater.lapse.1";
const keys = ["lodge","summit","raven","glory","weatherstick"];
const url = k => "https://webcams.skiwhitewater.com/webcams/time-lapse/"+k+".gif";
const legacy = ["https://weather.example/location?coords=synthetic",
  ...keys.map(k=>"https://webcams.skiwhitewater.com/webcams/"+k+"/current.jpg"),
  "https://avalanche.ca/en/map","https://avalanche.ca/forecasts/example","https://avalanche.ca/weather/forecast"];
const script = name => readFileSync(path.join(__dirname, "../extension/"+name+".js"),"utf8")
  .replace('"__WW_SITE__"',config);
function event() {
  const callbacks = [];
  return {addListener:f=>callbacks.push(f), send(...args){ for (const f of callbacks) f(...args); }};
}
function port(sender,name=channel) {
  return {sender,name,closed:false,posted:[],onDisconnect:event(),onMessage:event(),
    disconnect(){this.closed=true;},postMessage(m){this.posted.push(m);}};
}
const tick = () => new Promise(resolve=>setImmediate(resolve));
const tab = {active:true,incognito:false,id:1,windowId:2,url:parent};
const from = (top=false) => ({id:"fixture",frameId:top?0:3,documentId:top?"a":"b",
  documentLifecycle:"active",tab,url:top?parent:child,origin:new URL(top?parent:child).origin});

function worker({focused=true}={}) {
  const native = port();
  const request = [];
  const runtime = {id:"fixture",onConnect:event(),connectNative(host){
    assert.equal(host,"example.viewer"); return native;
  }};
  const chrome = {runtime,windows:{get:async () => ({focused})},
    tabs:{onActivated:event(),onRemoved:event(),onUpdated:event(),get:async()=>tab,sendMessage:async(id,msg,frame)=>{
      assert.equal(id,1);assert.equal(frame.frameId,0); request.push(msg);
    }}};
  const context = vm.createContext({chrome,crypto,URL,setTimeout,clearTimeout});
  vm.runInContext(script("worker"),context);
  function message(p,m) {
    p.onMessage.send(vm.runInContext("JSON.parse("+JSON.stringify(JSON.stringify(m))+")",context));
  }
  function connect(sender=from(),name=channel) {
    const p = port(sender,name);
    runtime.onConnect.send(p);return p;
  }
  return {connect,request,message,native,tabs:chrome.tabs};
}

test("five worker round trips require fresh parent, frame, native challenge and single acceptance",async()=>{
  for (const key of keys) {
    const {connect,request,message,native} = worker();
    const src=connect();
    assert(connect().closed);
    message(src,{key,href:url(key)});await tick();
    const name=channel+"."+request[0].token;
    for (const bad of [{frameId:1},{documentId:"b"},{url:parent+"2"},{tab:{...tab,id:9}}])
      assert(connect({...from(true),...bad},name).closed);
    const top=connect(from(true),name);
    assert.equal(native.posted[0].op,"ww.lapse.v1");
    message(native,{challenge:"a".repeat(32)});
    assert.deepEqual(src.posted,["verify"]);
    message(src,"current");await tick();
    assert.equal(native.posted.length,1);
    message(top,"current");await tick();
    assert.equal(top.posted[1],"cover");
    message(top,"bound");
    assert.equal(src.posted[1],"accept");
    message(src,"ready");
    assert.deepEqual({...native.posted[1]},{op:"play",key,href:url(key),nonce:"a".repeat(32)});
    message(native,{state:"opened"});message(native,{state:"closed"});
    assert.equal(src.posted[2],"closed");assert(top.closed && src.closed && native.closed);
  }
});
test("wrong sender, stale source, malformed request, race, disconnect and replay denial",async()=>{
  const {connect}=worker();
  for (const delta of [{id:"other"},{origin:"null"},{url:child+"?"},{frameId:0},
    {documentId:""},{documentLifecycle:"prerender"},{tab:{...tab,active:false}},
    {tab:{...tab,incognito:true}},{tab:{...tab,url:child}}])
    assert(connect({...from(),...delta}).closed);
  const good={key:"lodge",href:url("lodge")};
  for (const m of [{},[],null,"play",{...good,extra:1},{key:[],href:good.href},
    {...good,key:"summit"},{...good,key:"road"},{...good,href:good.href+"?"}]) {
    const w=worker(),src=w.connect();w.message(src,m);await tick();
    assert(src.closed);assert.equal(w.request.length,0);
  }
  for (const kind of ["focus","lost","duplicate","parent lost","replay","timeout"]) {
    const w=worker({focused:kind!=="focus"}),src=w.connect();
    w.message(src,good);
    if(kind==="lost")src.onDisconnect.send();
    if(kind==="duplicate")w.message(src,good);
    await tick();
    if(kind==="timeout")await new Promise(r=>setTimeout(r,3100));
    if(kind==="parent lost" || kind==="replay") {
      const top=w.connect(from(true),channel+"."+w.request[0].token);
      if(kind==="parent lost")top.onDisconnect.send();
      else {w.message(w.native,{challenge:"b".repeat(32)}); w.message(src,"current");w.message(src,"current");}
    }
    assert(src.closed);assert(w.native.posted.length<2);
  }
});

function content(index,area,options={}) {
  const key=keys[index], raw=options.raw ?? url(key);
  const events={}, p=port();
  const holder=area==="enlarged"?"dialog-camera-links":area==="gallery"?"gallery-history":"camlink";
  const tab=area==="gallery"?"webcams":"overview";
  const group=area==="enlarged"?"dialog-chips":area==="gallery"?"gallery-chips":"camchips";
  const selected=String(options.selected ?? index);
  const visible={isConnected:true,checkVisibility:()=>true,getBoundingClientRect:()=>({width:88,height:45})};
  const button={...visible,getAttribute:()=>selected};
  const a={...visible,href:url(key),getAttribute:()=>raw,dataset:{lapse:String(index)},
    closest:s=>s==="a[data-lapse]" && options.other ? null : a,
    focus:({preventScroll})=>{p.restored=preventScroll;},target:"_blank",rel:"noopener noreferrer",hasAttribute:()=>false};
  const nodes={
    [holder]:{dataset:{camera:selected},querySelectorAll:()=>[a],querySelector:()=>a},
    [tab]:{classList:{contains:()=>true}},
    [group]:{querySelector:()=>area==="compact"?{value:selected}:null,querySelectorAll:()=>[button]},
    "camera-dialog":{open:area==="enlarged"}};
  a.parentElement=nodes[holder];
  const top={},body={hasAttribute:f=>f==="data-resort-stills-demo"?!!options.demo:!options.off,
    append:()=>{}};
  const document={getElementById:id=>nodes[id],body,hidden:options.hidden,hasFocus:()=>true,
    querySelector:()=>({dataset:{tab}}),addEventListener:(name,f)=>events[name]=f,removeEventListener(){},
    createElement:()=>({style:{},addEventListener(){},append(){},showModal(){p.rejected=true;}})};
  let prevented=false;
  const ctx={MutationObserver:class {observe(){} disconnect(){}},self:{},top,parent:options.nested?{}:top,performance,document,
    location:{href:child,ancestorOrigins:[options.foreign?"https://bad.example":new URL(parent).origin]},
    addEventListener:(name,f)=>events[name]=f,removeEventListener(){},setInterval(){},clearInterval(){},
    chrome:{runtime:{connect:()=>p}}};
  vm.runInNewContext(script("content"),ctx);
  const click=()=>events[options.event||"click"]?.({target:a,type:options.event||"click",isTrusted:true,
    button:0,preventDefault(){prevented=true;},stopImmediatePropagation(){},...options.eventFields});
  click();click();
  return {p,prevented,events,document,a};
}

test("selected live anchor, both overview controls, gallery, dialog, rapid taps and return",()=>{
  for (const [index,key] of keys.entries()) for(const area of ["overview","compact","gallery","enlarged"]){
    const {p,prevented}=content(index,area);
    assert(prevented);assert.equal(p.posted.length,1);
    assert.deepEqual({...p.posted[0]},{key,href:url(key)});
    p.onMessage.send("verify");p.onMessage.send("accept");p.onMessage.send("closed");
    assert(p.restored && p.closed);
  }
});
test("legacy weather, still and bulletin clicks pass through, synthetic and invalid gestures cannot launch",()=>{
  for(const raw of legacy) {
    const {p,prevented}=content(0,"overview",{raw,other:true});
    assert(!prevented && !p.posted.length);
  }
  for(const options of [{foreign:true},{nested:true},{selected:2},{demo:true},{off:true},{hidden:true},
    {event:"auxclick"}, ...[{isTrusted:false},{button:1},{altKey:true},{ctrlKey:true},{defaultPrevented:true}]
      .map(eventFields=>({eventFields}))])assert(!content(0,"gallery",options).p.posted.length);
  assert(!content(5,"overview").p.posted.length);
  const x=content(0,"overview");x.events.blur();assert(x.p.closed);
});
test("deny raw URL variations before URL normalization",()=>{
  const u=url("lodge");
  for(const raw of ["",u+"?",u+"#",u+"/",u+"?q",u+"#id"," "+u,u+"\n",u.toUpperCase(),
    ...["http:","data:","blob:","javascript:","file:",""].map(s=>u.replace("https:",s)),
    ...["x@","user:pw@","evil.","127.0.0.1@"].map(s=>u.replace("//","//"+s)),
    ...[".",":443",":444","@example.org",".example.org"].map(s=>u.replace(".com/",".com"+s+"/")),
    ...["../lodge.gif","%6codge.gif","/lodge.gif","lodge.jpg","lodge.gif%00","x\\lodge.gif",
      "road.gif","summit.gif","Lodge.gif","./lodge.gif"].map(s=>u.replace("lodge.gif",s))]) {
    const {p}=content(0,"overview",{raw});
    assert(!p.posted.length && p.rejected);
  }
});
test("read-only source agreement at both pinned Mountain revisions",()=>{
  for(const rev of ["756b747485c983d31bb8a3849478f7b6c98cc1e5","e8d299a2ed29626ade4af596fc4df22264276cdb"]){
    const index=execFileSync("git",["-C",process.env.MOUNTAIN,"show",rev+":index.html"],{encoding:"utf8"});
    assert(index.includes("const resortImageHost = 'https://webcams.skiwhitewater.com/webcams';"));
    const cameras=index.split("const resortCameras = [")[1].split("].map")[0];
    assert.deepEqual(Array.from(cameras.matchAll(/key: '([a-z]+)'/g),m=>m[1]),keys);
    assert(index.includes('${resortImageHost}/time-lapse/${resortCameras[index].key}.gif'));
    for (const s of ["cam","galleryCam","dialogCam"])assert(index.includes("timeLapse("+s+")"));
    for (const id of ["camlink","gallery-history","dialog-camera-links"])assert(index.includes('id="'+id+'"'));
    assert(index.includes("!liveResortStills || index === roadCamera"));
  }
});

test("cover is safe after acceptance only, retirement and changed selection close the port",()=>{
  for (const cause of ["freeze","pagehide","changed"]) {
    const {document,p,events,a}=content(0,"compact");
    p.onMessage.send("verify");p.onMessage.send("accept");
    document.hidden=true;
    events.blur();events.visibilitychange();
    assert(!p.closed);
    if(cause==="changed"){a.dataset.lapse="3";events.visibilitychange();}
    else events[cause]();
    assert(p.closed);
  }
  const {document,p,events}=content(1,"overview");
  document.hidden=true;events.visibilitychange();assert(p.closed);
});
test("browser tab switch, discard, navigation and removal revoke the viewer",()=>{
  for (const reason of ["switch","removed","loading","discarded","url"]) {
    const {connect,tabs}=worker(),p=connect();
    tabs.onActivated.send({tabId:1,windowId:2});assert(!p.closed);
    if (reason==="switch")tabs.onActivated.send({tabId:3,windowId:2});
    else if (reason==="removed")tabs.onRemoved.send(1);
    else tabs.onUpdated.send(1,reason==="loading"?{status:"loading"}:{[reason]:true});
    assert(p.closed);
  }
});
test("parent binds the focused iframe, tolerates approved coverage, rejects detachment and route changes",()=>{
  for (const scenario of ["remove","route","early","wrong-frame","wrong-origin","pagehide"]) {
    const events={},runtime={id:"fixture",onMessage:event()},p=port();
    let connected=false;
    runtime.connect=()=>{connected=true;return p;};
    class HTMLIFrameElement {}
    const frame=Object.assign(new HTMLIFrameElement(),{src:child,isConnected:true,
      checkVisibility:()=>true,getBoundingClientRect:()=>({width:400,height:600}),hasAttribute:()=>false});
    const document={activeElement:frame,hasFocus:()=>true,
      addEventListener:(name,f)=>events[name]=f,removeEventListener(){}};
    const location=new URL(parent);
    const top={};
    vm.runInNewContext(script("content"),{document,location,self:top,top,chrome:{runtime},
      MutationObserver:class{observe(){} disconnect(){}},HTMLIFrameElement,
      addEventListener:(name,f)=>events[name]=f,removeEventListener(){},setInterval(){},clearInterval(){}});
    if(scenario==="wrong-frame")frame.src=child+"bad";
    if(scenario==="wrong-origin")location.href="https://wrong.example/";
    runtime.onMessage.send({op:channel,token:"c".repeat(32)},{id:runtime.id},()=>{});
    if(scenario.startsWith("wrong")){assert(!connected);continue;}
    p.onMessage.send("verify");
    if(scenario!=="early")p.onMessage.send("cover");
    document.hidden=true;document.activeElement=null;events.visibilitychange();
    if(scenario==="early"){assert(p.closed);continue;}
    assert(!p.closed);assert.deepEqual(p.posted,["current","bound"]);
    if(scenario==="remove")frame.isConnected=false;
    if(scenario==="route")location.href=parent+"/other";
    if(scenario==="pagehide")events.pagehide();else events.popstate();
    assert(p.closed);
  }
});
