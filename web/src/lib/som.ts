import { arquivo, guarda } from "./guarda.svelte";
import SignalsmithStretch from "signalsmith-stretch";
import type { DadosPalco } from "./api";
import { Afinador } from "./afinador";

/** Toca voz e instrumental em perfeita sincronia, muda o tom e escuta o microfone. */
export class Som {
  ctx = new AudioContext({ latencyHint: "interactive" });
  #voz = this.ctx.createGain();
  #inst = this.ctx.createGain();
  #ganho = this.ctx.createGain();
  #saida = this.ctx.createGain();
  #estica: Awaited<ReturnType<typeof SignalsmithStretch>> | null = null;
  #lat = 0;
  #bufs: { b: AudioBuffer; n: GainNode }[] = [];
  #fontes: AudioBufferSourceNode[] = [];
  #ini = 0;
  #pos = 0;
  #vez = 0;
  tocando = false;
  tom = 0;
  duracao = 0;
  separada = false;
  aoTerminar: () => void = () => {};

  constructor() {
    this.#voz.connect(this.#ganho);
    this.#inst.connect(this.#ganho);
    this.#ganho.connect(this.#saida);
    this.#saida.connect(this.ctx.destination);
  }

  async carregar(d: DadosPalco): Promise<void> {
    this.parar();
    this.#bufs = [];
    const pega = async (nome: string) => {
      const r = await guarda.pegar(arquivo(d.musica, `${nome}.ogg`));
      if (!r.ok) throw new Error("O áudio não chegou. Confira a ligação com o NAS.");
      return this.ctx.decodeAudioData(await r.arrayBuffer());
    };
    this.separada = !!d.musica.separada;
    if (this.separada) {
      const [v, i] = await Promise.all([pega("voz"), pega("instrumental")]);
      this.#bufs = [{ b: v, n: this.#voz }, { b: i, n: this.#inst }];
    } else this.#bufs = [{ b: await pega("original"), n: this.#inst }];
    this.duracao = Math.max(...this.#bufs.map((x) => x.b.duration));
    this.#ganho.gain.value = 10 ** (d.musica.ganho / 20);
    this.#pos = 0;
  }

  /** Tempo da música que está saindo da caixa de som neste instante. */
  get tempo(): number {
    if (!this.tocando) return this.#pos;
    const sai = this.ctx.outputLatency || this.ctx.baseLatency || 0;
    return Math.min(this.duracao, Math.max(0, this.#pos + this.ctx.currentTime - this.#ini - sai - (this.tom ? this.#lat : 0)));
  }

  async tocar(): Promise<void> {
    if (this.tocando || !this.#bufs.length) return;
    await this.ctx.resume();
    const vez = ++this.#vez;
    this.#ini = this.ctx.currentTime + 0.08;
    this.#saida.gain.cancelScheduledValues(0);
    this.#saida.gain.setValueAtTime(0, this.#ini);
    this.#saida.gain.linearRampToValueAtTime(1, this.#ini + 0.05);
    this.#fontes = this.#bufs.map(({ b, n }) => {
      const f = new AudioBufferSourceNode(this.ctx, { buffer: b });
      f.connect(n);
      f.start(this.#ini, Math.min(this.#pos, b.duration));
      return f;
    });
    const longa = this.#bufs.reduce((m, x, i) => (x.b.duration > this.#bufs[m]!.b.duration ? i : m), 0);
    this.#fontes[longa]!.onended = () => {
      if (vez === this.#vez && this.tocando) {
        this.tocando = false;
        this.#pos = this.duracao;
        this.aoTerminar();
      }
    };
    this.tocando = true;
  }

  pausar(): void {
    if (!this.tocando) return;
    this.#pos = this.tempo;
    this.#soltar();
  }

  #soltar(): void {
    this.#vez++;
    this.tocando = false;
    const t = this.ctx.currentTime;
    this.#saida.gain.cancelScheduledValues(0);
    this.#saida.gain.setTargetAtTime(0, t, 0.02);
    for (const f of this.#fontes) f.stop(t + 0.1);
    this.#fontes = [];
  }

  parar(): void {
    if (this.tocando) this.#soltar();
    this.#pos = 0;
  }

  async ir(t: number): Promise<void> {
    const ia = this.tocando;
    if (ia) this.#soltar();
    this.#pos = Math.max(0, Math.min(this.duracao - 0.1, t));
    if (ia) {
      await new Promise((r) => setTimeout(r, 110));
      await this.tocar();
    }
  }

  volumes(voz: number, inst: number): void {
    const t = this.ctx.currentTime;
    this.#voz.gain.setTargetAtTime(voz, t, 0.03);
    this.#inst.gain.setTargetAtTime(this.separada ? inst : 1, t, 0.03);
  }

  /** Pedidos seguidos (apertar "+" três vezes) andam em fila, para não criar dois processadores. */
  mudarTom(n: number): Promise<void> {
    this.#filaTom = this.#filaTom.catch(() => {}).then(() => this.#aplicarTom(n));
    return this.#filaTom;
  }
  #filaTom: Promise<void> = Promise.resolve();

  async #aplicarTom(n: number): Promise<void> {
    if (n === this.tom) return;
    if (n && !this.#estica) {
      const e = await SignalsmithStretch(this.ctx, { numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [2] });
      await e.start();
      this.#lat = Number(await e.latency());
      e.connect(this.#saida);
      this.#estica = e;
    }
    const e = this.#estica;
    if (n && e) {
      await e.schedule({ active: true, semitones: n });
      if (!this.tom) { this.#ganho.disconnect(); this.#ganho.connect(e); }
    } else if (this.tom) {
      this.#ganho.disconnect();
      this.#ganho.connect(this.#saida);
      await e?.schedule({ active: false });
    }
    this.tom = n;
  }

  // -- microfone ---------------------------------------------------------------------------------
  #mic: MediaStream | null = null;
  #ana: AnalyserNode | null = null;
  #retorno: GainNode | null = null;
  #afinador: Afinador | null = null;
  #amostras = new Float32Array(4096);
  temMic = false;

  get nivelMic(): number { return this.#afinador?.nivel ?? 0; }

  async ligarMic(id = "", eco = false): Promise<void> {
    this.desligarMic();
    if (!navigator.mediaDevices) throw new Error("Neste endereço o navegador não libera o microfone. Abra pelo botão Abrir Cantoria, no programa do PC, ou pelo endereço https.");
    this.#mic = await navigator.mediaDevices.getUserMedia({
      audio: { deviceId: id ? { exact: id } : undefined, echoCancellation: eco, noiseSuppression: false, autoGainControl: false },
    });
    await this.ctx.resume();
    const f = this.ctx.createMediaStreamSource(this.#mic);
    this.#ana = new AnalyserNode(this.ctx, { fftSize: 4096 });
    f.connect(this.#ana);
    // Voz na caixa, com um eco curto de casa de show. Começa mudo.
    this.#retorno = new GainNode(this.ctx, { gain: 0 });
    const corta = new BiquadFilterNode(this.ctx, { type: "highpass", frequency: 110 });
    const eco1 = new DelayNode(this.ctx, { delayTime: 0.17 }), volta = new GainNode(this.ctx, { gain: 0.28 });
    const molhado = new GainNode(this.ctx, { gain: 0.22 });
    f.connect(corta).connect(this.#retorno);
    corta.connect(eco1).connect(volta).connect(eco1);
    eco1.connect(molhado).connect(this.#retorno);
    this.#retorno.connect(this.ctx.destination);
    this.#afinador = new Afinador(this.ctx.sampleRate);
    this.temMic = true;
  }

  retorno(v: number): void { this.#retorno?.gain.setTargetAtTime(v, this.ctx.currentTime, 0.05); }

  desligarMic(): void {
    this.#mic?.getTracks().forEach((t) => t.stop());
    this.#retorno?.disconnect();
    this.#mic = this.#ana = this.#retorno = this.#afinador = null;
    this.temMic = false;
  }

  ouvirMic(): number {
    if (!this.#ana || !this.#afinador) return NaN;
    this.#ana.getFloatTimeDomainData(this.#amostras);
    return this.#afinador.medir(this.#amostras);
  }

  fechar(): void {
    this.parar();
    this.desligarMic();
    void this.ctx.close();
  }
}
