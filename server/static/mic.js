// Zet microfoongeluid om naar 22050 Hz, mono, 16 bit, in blokken van 20 ms.
class Mic extends AudioWorkletProcessor {
  constructor() {
    super();
    this.step = sampleRate / 22050;
    this.acc = 0;
    this.n = 0;
    this.pos = 0;
    this.out = new Int16Array(441);
    this.i = 0;
  }

  process(inputs) {
    const ch = inputs[0][0];
    if (!ch) return true;
    for (const v of ch) {
      this.acc += v;
      this.n++;
      this.pos++;
      if (this.pos >= this.step) {
        this.pos -= this.step;
        this.out[this.i++] = Math.max(-1, Math.min(1, this.acc / this.n)) * 32767;
        this.acc = 0;
        this.n = 0;
        if (this.i === 441) {
          this.port.postMessage(this.out.buffer, [this.out.buffer]);
          this.out = new Int16Array(441);
          this.i = 0;
        }
      }
    }
    return true;
  }
}

registerProcessor("mic", Mic);
