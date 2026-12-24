// Sound from this browser to the server: "mic" is the microphone, "cap" the sound of this computer.
import {$$, msg} from "./core.js";

const inputs = {};
export const has = k => !!inputs[k];
const mark = () =>
    ["mic", "cap"].forEach(k => $$("button." + k).forEach(b => b.setAttribute("aria-pressed", !!inputs[k])));

export function stop(k) {
  const o = inputs[k];
  if (!o) return;
  delete inputs[k];
  o.stream.getTracks().forEach(t => t.stop());
  o.ctx.close();
  if (o.ws) o.ws.close();
  if (o.lock) o.lock.release().catch(() => {});
  mark();
}

export async function start(k) {
  if (inputs[k]) return stop(k);
  const md = navigator.mediaDevices;
  if (!md || (k === "cap" && !md.getDisplayMedia))
    return msg(k === "cap" ? "This only works in Chrome or Edge on a computer"
        : "The microphone only works over https");
  const raw = {echoCancellation: false, noiseSuppression: false, autoGainControl: false};
  let stream;
  try {
    stream = k === "mic" ? await md.getUserMedia({audio: raw})
      : await md.getDisplayMedia({video: {frameRate: 1}, audio: {...raw, suppressLocalAudioPlayback: false},
          systemAudio: "include"});
  } catch (e) {
    return msg(e.name === "NotAllowedError" ? "You did not allow access to the sound" : `No sound: ${e.message}`);
  }
  if (!stream.getAudioTracks().length) {
    stream.getTracks().forEach(t => t.stop());
    return msg('There is no sound in it. Choose "Entire screen" and turn on "Also share system audio".');
  }
  const ctx = new AudioContext(), o = inputs[k] = {stream, ctx};
  await ctx.audioWorklet.addModule("/static/mic.js");
  const node = new AudioWorkletNode(ctx, "mic", {numberOfOutputs: 0, channelCount: 1, channelCountMode: "explicit"});
  const open = () => {
    if (inputs[k] !== o) return;
    o.ws =
        new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws?stil=1&bron=${k === "cap" ? "pc" : "gsm"}`);
    o.ws.onclose = () => setTimeout(open, 1500);
  };
  open();
  node.port.onmessage = e => {if (o.ws.readyState === 1 && o.ws.bufferedAmount < 20000) o.ws.send(e.data);};
  ctx.createMediaStreamSource(new MediaStream(stream.getAudioTracks())).connect(node);
  await ctx.resume();
  stream.getAudioTracks()[0].onended = () => stop(k);
  if (k === "mic" && navigator.wakeLock) o.lock = await navigator.wakeLock.request("screen").catch(() => null);
  mark();
}

document.addEventListener("click", e => {
  const b = e.target.closest("button.mic, button.cap");
  if (b) start(b.classList.contains("mic") ? "mic" : "cap");
});
