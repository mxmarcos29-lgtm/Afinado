/** O sobe e desce da nota antes de parar no valor certo. */
export interface Suspense { ms: number; em(ms: number): number }

const suave = (x: number) => (1 - Math.cos(Math.PI * x)) / 2;

/** `sorte` entre 0 e 1 muda o caminho, para ninguém adivinhar a nota pelo jeito que o número anda. */
export function suspense(nota: number, sorte: () => number = Math.random): Suspense {
  // Chega por cima ou por baixo. Perto das pontas só há um lado com espaço.
  const lado = nota > 92 ? -1 : nota < 8 ? 1 : sorte() < 0.5 ? -1 : 1;
  const cabe = (v: number) => Math.min(100, Math.max(0, v));
  const pontos: [duracao: number, valor: number][] = [
    [900, 72 + 24 * sorte()],
    [800, 12 + 25 * sorte()],
    [800, cabe(nota + 16 * -lado)],
    [750, cabe(nota + 11 * lado)],
    [700, cabe(nota + 5 * -lado)],
    [650, cabe(nota + 7 * lado)],
    [450, cabe(nota + 7 * lado)], // segura um instante, como se fosse parar ali
    [900, nota],
  ];
  const ms = pontos.reduce((s, p) => s + p[0], 0);
  return {
    ms,
    em(t) {
      if (t >= ms) return nota;
      let de = 0;
      for (const [dura, ate] of pontos) {
        if (t < dura) return de + (ate - de) * suave(Math.max(0, t) / dura);
        t -= dura;
        de = ate;
      }
      return nota;
    },
  };
}
