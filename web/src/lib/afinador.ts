/** Altura da voz no microfone, em número MIDI (método de McLeod). NaN quando não há canto. */
export class Afinador {
  #meio: Float32Array;
  #n: Float32Array;
  #lagMin: number;
  #lagMax: number;
  #taxa: number;
  nivel = 0;

  constructor(taxa: number, readonly tamanho = 4096, private minHz = 70, private maxHz = 1000) {
    this.#taxa = taxa / 2; // meia taxa basta para a voz e custa um quarto
    this.#meio = new Float32Array(tamanho / 2);
    this.#lagMin = Math.floor(this.#taxa / this.maxHz);
    this.#lagMax = Math.ceil(this.#taxa / this.minHz);
    this.#n = new Float32Array(this.#lagMax + 2);
  }

  medir(x: Float32Array, porta = 0.008): number {
    const m = this.#meio, n = m.length, d = this.#n;
    let e = 0;
    for (let i = 0; i < n; i++) {
      const v = (x[2 * i]! + x[2 * i + 1]!) / 2;
      m[i] = v;
      e += v * v;
    }
    this.nivel = Math.sqrt(e / n);
    if (this.nivel < porta) return NaN;
    const w = n - this.#lagMax - 1;
    let m0 = 0;
    for (let i = 0; i < w; i++) m0 += m[i]! ** 2;
    let ml = m0, pico = 0;
    d[0] = 1;
    for (let l = 1; l <= this.#lagMax + 1; l++) {
      ml += m[w + l - 1]! ** 2 - m[l - 1]! ** 2;
      let r = 0;
      for (let i = 0; i < w; i++) r += m[i]! * m[i + l]!;
      d[l] = (2 * r) / (m0 + ml + 1e-12);
    }
    let l = 1;
    while (l < this.#lagMax && d[l]! > 0) l++; // sai do pico do zero
    const topos: number[] = [];
    for (; l <= this.#lagMax; l++) {
      if (l >= this.#lagMin && d[l]! > 0.5 && d[l]! >= d[l - 1]! && d[l]! > d[l + 1]!) {
        topos.push(l);
        pico = Math.max(pico, d[l]!);
      }
    }
    if (pico < 0.8) return NaN; // ruído, fala soprada ou música vazando
    const t = topos.find((k) => d[k]! >= pico * 0.9)!;
    const a = d[t - 1]!, b = d[t]!, c = d[t + 1]!;
    const fino = t + (a - c) / (2 * (a - 2 * b + c) || 1);
    return 69 + 12 * Math.log2(this.#taxa / fino / 440);
  }
}
