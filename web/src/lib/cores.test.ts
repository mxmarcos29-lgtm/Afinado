import { expect, it } from "vitest";
import { AZUL, CREME, DEGRADE, LARANJA, tabela, TINTA, VERMELHO } from "./cores";

const em = (t: Uint8Array, p: number) => [...t.slice(Math.round(p * 1023) * 4, Math.round(p * 1023) * 4 + 4)];
const cor = (c: string) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));

it("passa por cada cor da lista, na ordem", () => {
  const t = tabela(DEGRADE);
  [TINTA, AZUL, CREME, LARANJA, VERMELHO, TINTA].forEach((c, i) => em(t, i / 5).slice(0, 3).forEach((v, j) => expect(Math.abs(v - cor(c)[j]!)).toBeLessThanOrEqual(4)));
});
it("entre o azul e o creme fica claro e azulado, sem cinza", () => {
  const [r, g, b] = em(tabela(DEGRADE), 0.3) as [number, number, number];
  expect(b).toBeGreaterThan(225);
  expect(b - r).toBeGreaterThan(50);
  expect(g).toBeGreaterThan(140);
});
it("cor nula é transparente", () => {
  const t = tabela([[0.4, null], [0.6, AZUL]]);
  expect(em(t, 0.1)[3]).toBe(0);
  expect(em(t, 0.9)).toEqual([...cor(AZUL), 255]);
});
