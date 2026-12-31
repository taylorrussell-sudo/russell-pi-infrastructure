const session = JSON.parse(decodeURIComponent(document.querySelector("meta").content));
const channel = new MessageChannel();
parent.postMessage({type:"mountain-connect",nonce:session.nonce},session.origin,[channel.port2]);
const action = document.querySelector("button");
const status = document.querySelector("p");
channel.port1.onmessage = ({data}) => {
  if (data.op === "lapse-cancel") {
    status.textContent = "Cancelled · Snow Plot retained";
    action.focus();
  }
};
action.onclick = e => {
  if (!e.isTrusted) return;
  status.textContent = "Manual fallback available";
  channel.port1.postMessage({op:"time-lapse",key:"weatherstick",enlarged:true});
};
