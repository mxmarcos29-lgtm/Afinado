import type { NotaMusical, Verso } from "./api";

export type Exigencia = "leve" | "normal" | "dura";
/**
 * Distância em semitons que ainda vale tudo, a que já não vale nada, e a curva: quanto menor, mais a nota sobe para
 * quem canta mais ou menos. No normal, um amador comum fica perto de 85 e quem desafina com vontade, perto de 70.
 */
const TOLERA: Record<Exigencia, [cheio: number, zero: number, curva: number]> = { leve: [1.4, 3.8, 0.5], normal: [1, 3.2, 0.55], dura: [0.8, 2.4, 0.75] };
const atrasos = (max: number) => Array.from({ length: Math.round(max / 0.02) + 1 }, (_, i) => i * 0.02);
export type Juizo = "Perfeito" | "Ótimo" | "Bom" | "Quase";
export interface Resultado { nota: number; afinacao: number; presenca: number; ritmo: number }

/** A nota que vai para a tela, inteira. Quem chega perto às vezes leva 100: uma chance em cinco com 90, mais da metade com 99. */
export function premiar(nota: number, sorte = Math.random()): number {
  const n = Math.round(nota);
  return n >= 90 && sorte < 0.2 + 0.04 * (n - 90) ? 100 : n;
}

/** Diferença até a nota em semitons, sem ligar para a oitava: homem canta música de mulher e vice-versa. */
export function distancia(voz: number, nota: number): number {
  const d = (((voz - nota) % 12) + 12) % 12;
  return d > 6 ? d - 12 : d;
}

/**
 * Dá a nota comparando o canto com a melodia do cantor original.
 * O atraso do microfone é descoberto sozinho: contas paralelas para vários atrasos, e vale a melhor.
 */
export class Juiz {
  #quadros: { t: number; dt: number; voz: number }[] = [];
  #i = 0;
  #atrasos: number[];
  #pontos: Float64Array;
  #melhor = 3;
  #versos: { ini: number; fim: number; notas: NotaMusical[] }[];
  #julgados = 0;
  tom = 0;

  constructor(private notas: NotaMusical[], versos: Verso[], private exigencia: Exigencia = "normal", atrasoMax = 0.3) {
    this.#atrasos = atrasos(atrasoMax); // microfone + caixa de som; pelo celular, também a rede
    this.#pontos = new Float64Array(this.#atrasos.length);
    this.#versos = versos
      .map((v) => ({ ini: v.ini, fim: v.fim, notas: notas.filter((n) => n[0] < v.fim && n[1] > v.ini) }))
      .filter((v) => v.notas.length > 0);
  }

  get atraso() { return this.#atrasos[this.#melhor]!; }
  get temMelodia() { return this.notas.length > 0; }

  valor(d: number): number {
    const [cheio, zero] = TOLERA[this.exigencia];
    const a = Math.abs(d);
    return a <= cheio ? 1 : a >= zero ? 0 : (zero - a) / (zero - cheio);
  }

  notaEm(t: number): NotaMusical | null {
    const ns = this.notas;
    while (this.#i > 0 && ns[this.#i - 1]![1] > t) this.#i--;
    while (this.#i < ns.length && ns[this.#i]![1] <= t) this.#i++;
    const n = ns[this.#i];
    return n && n[0] <= t ? n : null;
  }

  /** t = tempo da música que está saindo da caixa de som agora; voz = altura do microfone ou NaN. */
  ouvir(t: number, dt: number, voz: number): void {
    const v = voz - this.tom;
    this.#quadros.push({ t, dt, voz: v });
    if (Number.isNaN(v)) return;
    this.#atrasos.forEach((a, k) => {
      const n = this.notaEm(t - a);
      if (n) this.#pontos[k]! += dt * (this.valor(distancia(v, n[2])) - 0.3);
    });
    // Só troca quando a vantagem é clara, para a nota não ficar pulando.
    const m = this.#pontos.indexOf(Math.max(...this.#pontos));
    if (this.#pontos[m]! > this.#pontos[this.#melhor]! * 1.03 + 0.1) this.#melhor = m;
  }

  #conta(notas: NotaMusical[], ini: number, fim: number) {
    let dentro = 0, certo = 0, cantou = 0, total = 0, noTempo = 0;
    for (const n of notas) total += n[1] - n[0];
    const entradas = new Map<NotaMusical, boolean>();
    let j = 0;
    for (const q of this.#quadros) {
      const t = q.t - this.atraso;
      if (t < ini - 0.3 || t > fim + 0.3) continue;
      while (j < notas.length && notas[j]![1] <= t) j++;
      while (j > 0 && notas[j - 1]![1] > t) j--;
      const n = notas[j];
      if (!n || n[0] > t) continue;
      dentro += q.dt;
      if (Number.isNaN(q.voz)) continue;
      cantou += q.dt;
      const v = this.valor(distancia(q.voz, n[2]));
      certo += q.dt * v;
      if (v > 0.5 && t - n[0] < Math.min(0.25, (n[1] - n[0]) * 0.8)) entradas.set(n, true);
    }
    noTempo = entradas.size;
    return { dentro, certo, cantou, total, noTempo };
  }

  /** Verso que acabou agora, para mostrar o juízo na tela. */
  verso(t: number): { juizo: Juizo; valor: number } | null {
    const v = this.#versos[this.#julgados];
    if (!v || t < v.fim + this.atraso + 0.15) return null;
    this.#julgados++;
    const c = this.#conta(v.notas, v.ini, v.fim);
    if (c.dentro < 0.2) return null;
    const x = c.certo / Math.max(c.dentro, 1e-6);
    return { valor: x, juizo: x >= 0.72 ? "Perfeito" : x >= 0.5 ? "Ótimo" : x >= 0.27 ? "Bom" : "Quase" };
  }

  /** Nota do que já passou. Quem pula a música no meio é julgado só pelo que cantou. */
  resultado(): Resultado {
    const ate = this.#quadros.at(-1)?.t ?? 0;
    const ns = this.notas.filter((n) => n[0] < ate - this.atraso);
    const c = this.#conta(ns, -1, ate);
    if (c.dentro < 0.5 || !ns.length) return { nota: 0, afinacao: 0, presenca: 0, ritmo: 0 };
    const afinacao = c.cantou > 0 ? c.certo / c.cantou : 0;
    const presenca = Math.min(1, c.cantou / c.dentro / 0.85); // respirar no meio da nota é normal
    const ritmo = Math.min(1, c.noTempo / ns.length / 0.85);
    // Só fazer barulho não pontua: presença e ritmo valem na medida em que há afinação.
    const cru = 0.7 * afinacao * presenca + 0.15 * presenca * Math.sqrt(afinacao) + 0.15 * ritmo;
    return { nota: 100 * Math.min(1, cru ** TOLERA[this.exigencia][2]), afinacao: afinacao * 100, presenca: presenca * 100, ritmo: ritmo * 100 };
  }

  voltar(t: number): void {
    this.#quadros = this.#quadros.filter((q) => q.t < t);
    this.#julgados = Math.max(0, this.#versos.findIndex((v) => v.fim > t));
  }
}

/**
 * Acerta o relógio do celular com o do palco. O menor intervalo entre "saiu de lá" e "chegou aqui" é o da rede sem
 * engasgo; o que passar disso é engasgo e não pode deslocar o canto.
 */
export class RelogioDoCelular {
  #vistos: { quando: number; dif: number }[] = [];
  /** Recebe a hora do celular e a daqui, em ms; devolve a hora daqui em que aquilo aconteceu. */
  acertar(la: number, aqui: number): number {
    this.#vistos = this.#vistos.filter((x) => aqui - x.quando < 15000);
    this.#vistos.push({ quando: aqui, dif: aqui - la });
    return la + Math.min(...this.#vistos.map((x) => x.dif));
  }
}
