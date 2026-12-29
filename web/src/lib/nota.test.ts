import { describe, expect, it } from "vitest";
import type { NotaMusical, Verso } from "./api";
import { Afinador } from "./afinador";
import { distancia, Juiz, premiar, RelogioDoCelular } from "./nota";

const notas: NotaMusical[] = Array.from({ length: 24 }, (_, i) => [i * 0.6 + 1, i * 0.6 + 1.5, 57 + [0, 2, 4, 5, 7, 4][i % 6]!]);
const versos: Verso[] = [0, 1, 2, 3].map((k) => ({ ini: 1 + k * 3.6, fim: 1 + k * 3.6 + 3.5, certeza: 1, palavras: [] }));

function cantar(f: (n: number, t: number) => number, atraso = 0, tom = 0) {
  const j = new Juiz(notas, versos);
  j.tom = tom;
  const juizos: string[] = [];
  for (let t = 0; t < 17; t += 1 / 60) {
    const n = notas.find((x) => x[0] <= t - atraso && x[1] > t - atraso);
    j.ouvir(t, 1 / 60, n ? f(n[2], t) : NaN);
    const v = j.verso(t);
    if (v) juizos.push(v.juizo);
  }
  return { ...j.resultado(), juizos, atraso: j.atraso };
}

describe("nota", () => {
  it("canto perfeito tira nota máxima", () => {
    const r = cantar((n) => n);
    expect(r.nota).toBeGreaterThan(97);
    expect(r.juizos).toEqual(Array(4).fill("Perfeito"));
  });
  it("a oitava não importa", () => expect(cantar((n) => n - 12).nota).toBeGreaterThan(97));
  it("descobre o atraso do microfone", () => {
    const r = cantar((n) => n, 0.2);
    expect(r.atraso).toBeCloseTo(0.2, 1);
    expect(r.nota).toBeGreaterThan(94);
  });
  it("acompanha a mudança de tom", () => expect(cantar((n) => n - 3, 0, -3).nota).toBeGreaterThan(97));
  it("quanto pior o canto, menor a nota", () => {
    const vib = (a: number) => cantar((n, t) => n + a * Math.sin(t * 9)).nota;
    expect(vib(0.5)).toBeGreaterThan(90);
    expect(vib(2)).toBeLessThan(vib(1));
    expect(vib(3)).toBeLessThan(vib(2));
  });
  it("uma nota só, do começo ao fim, não engana", () => expect(cantar(() => 57).nota).toBeLessThan(72));
  it("é generosa com quem canta mais ou menos", () => {
    // cada nota sai um tom para cima ou para baixo, e uma em cada oito não sai
    const amador = cantar((n, t) => (Math.floor(t / 0.6) % 8 === 7 ? NaN : n + [2, -0.5, 1, -2, 0.3, 1.5, -1][Math.floor(t / 0.6) % 7]!)).nota;
    expect(amador).toBeGreaterThan(78);
    expect(amador).toBeLessThan(93);
  });
  it("em silêncio, zero", () => expect(cantar(() => NaN).nota).toBe(0));
});

describe("pelo celular", () => {
  it("rede que engasga não derruba a nota", () => {
    const j = new Juiz(notas, versos, "normal", 0.5), r = new RelogioDoCelular();
    const chegadas: { aqui: number; la: number; voz: number }[] = [];
    let s = 7;
    for (let ms = 0; ms < 17000; ms += 50) {
      const n = notas.find((x) => x[0] <= ms / 1000 - 0.05 && x[1] > ms / 1000 - 0.05);
      s = (s * 16807) % 2147483647;
      // relógio 1 hora à frente, 90 ms de rede e até 250 ms de engasgo
      chegadas.push({ la: ms + 3.6e6, aqui: ms + 90 + (s % 5 === 0 ? s % 250 : s % 15), voz: n ? n[2] : NaN });
    }
    for (const c of chegadas) j.ouvir(r.acertar(c.la, c.aqui) / 1000, 0.05, c.voz);
    expect(j.resultado().nota).toBeGreaterThan(93);
  });
});

describe("afinador", () => {
  const onda = (hz: number, g = 0.2) => Float32Array.from({ length: 4096 }, (_, i) =>
    g * [1, 0.6, 0.4, 0.25].reduce((s, a, h) => s + a * Math.sin((2 * Math.PI * hz * (h + 1) * i) / 48000), 0));
  it.each([82.4, 110, 220, 440, 880])("acha %d Hz", (hz) => {
    expect(new Afinador(48000).medir(onda(hz))).toBeCloseTo(69 + 12 * Math.log2(hz / 440), 1);
  });
  it("ignora silêncio e ruído", () => {
    const a = new Afinador(48000);
    expect(a.medir(onda(220, 0.0005))).toBeNaN();
    let s = 1;
    expect(a.medir(Float32Array.from({ length: 4096 }, () => ((s = (s * 16807) % 2147483647) / 2147483647 - 0.5) * 0.4))).toBeNaN();
  });
  it("dobra a oitava certa", () => expect(distancia(69, 57)).toBe(0));
});

describe("nota da tela", () => {
  it("é inteira, e só quem chega perto pode levar 100", () => {
    expect([0, 3.4, 62.5, 89.4].map((n) => premiar(n, 0))).toEqual([0, 3, 63, 89]);
    expect(premiar(89.6, 0)).toBe(100);
    expect([90, 95.2, 99].map((n) => premiar(n, 0.999))).toEqual([90, 95, 99]);
    expect(premiar(100, 0.999)).toBe(100);
  });
  it("quanto mais perto, maior a chance, e nunca é certo", () => {
    const vezes = (n: number) => Array.from({ length: 1000 }, (_, i) => premiar(n, i / 1000)).filter((x) => x === 100).length;
    expect([90, 95, 99].map(vezes)).toEqual([200, 400, 560]);
  });
});
