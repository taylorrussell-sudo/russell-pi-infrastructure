import test from "node:test";
import assert from "node:assert/strict";
import {authorize, cameras, literal, observe} from "./policy.mjs";
const ctx = {wall:true, frame:true, enabled:true, primary:true, trusted:true,
             visible:true, selection:"lodge", area:"overview"};
const url = literal("lodge");
const msg = {op:"lapse", key:"lodge"};
test("five exact key round trips in three areas", () => {
  assert.deepEqual(cameras, ["lodge", "summit", "raven", "glory", "weatherstick"]);
  for (const key of cameras) for (const area of ["overview", "gallery", "enlarged"]) {
    const expected = "https://camera.example/webcams/time-lapse/" + key + ".gif";
    const action = observe({...ctx, selection:key, area}, key, expected);
    assert.deepEqual(action, {op:"lapse", key});
    assert.equal(authorize(true, true, action), expected);
  }
});
const bad = [
  "", null, [url], {href:url}, url+"?", url+"?v=1", url+"#", url+"#x", " "+url, url+"\n",
  url.replace("https:", ""), url.replace("https", "http"), "file:///lodge.gif",
  "javascript:void(0)", "data:image/gif;base64,AA==", "blob:https://camera.example/id",
  ...["user@", "user:pw@", "@", "other.", "127.0.0.1@", "camera.example@"].map(x=>url.replace("//","//"+x)),
  ...[":443", ":81", ".", ".other.example", "@other.example", "%2e", ":"].map(x=>url.replace("example/", "example"+x+"/")),
  ...["127.0.0.1", "localhost", "[::1]", "CAMERA.example", "camera-example.test"].map(x=>url.replace("camera.example",x)),
  ...["/lodge.gif", "a/../lodge.gif", "%2e/lodge.gif", "l%6fdge.gif", "lodge.gif/",
      "lodge.gif%00", "lodge.gif%2F..", "LOdge.gif", "road.gif", "lodge.jpg",
      "lodge.gif;v", "a\\..\\lodge.gif", "summit.gif"].map(x=>url.replace("lodge.gif",x))
];
test(bad.length + " altered raw destinations denied before normalization", () => {
  for (const raw of bad) assert.equal(observe(ctx,"lodge",raw),null);
});
test("loss of authority or selection", () => {
  for (const field of Object.keys(ctx)) {
    for (const value of [false, undefined, "true"]) {
      assert.equal(observe({...ctx,[field]:value},"lodge",url),null);
    }
  }
  assert.equal(observe({...ctx,selection:"summit"},"lodge",url),null);
  assert.equal(authorize(false,true,msg),null);
  assert.equal(authorize(true,false,msg),null);
});
test("no destination input, malformed messages, unknown camera or prototype keys", () => {
  for (const key of ["road","snowplot","__proto__","constructor","",3,["lodge"],null,undefined,url]) {
    assert.equal(authorize(true,true,{...msg,key}),null);
    assert.equal(observe({...ctx,selection:key},key,undefined),null);
  }
  for (const data of [null, [], 1, {}, "lodge", Object.create(msg), {op:"lapse"},
      {...msg,op:"launch"}, {...msg, url}, {...msg,approved:true}]) {
    assert.equal(authorize(true,true,data),null);
  }
});
