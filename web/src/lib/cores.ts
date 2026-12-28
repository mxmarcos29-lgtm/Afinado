export const CREME = "#fff0dc", LARANJA = "#ff8f2b", VERMELHO = "#e8382c", AZUL = "#1f4bff", TINTA = "#07080f";
export type Parada = [pos: number, cor: string | null];
/** O degradê da casa. O creme no meio não deixa o azul e o laranja virarem cinza onde se encontram. */
export const DEGRADE: Parada[] = [TINTA, AZUL, CREME, LARANJA, VERMELHO, TINTA].map((c, i) => [i / 5, c]);
export const BRASA: Parada[] = [[0, CREME], [0.3, LARANJA], [0.8, LARANJA], [1, VERMELHO]];

type Tres = [number, number, number];
const linear = (c: number) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const tela = (c: number) => { const x = Math.min(1, Math.max(0, c)); return 255 * (x <= 0.0031308 ? 12.92 * x : 1.055 * x ** (1 / 2.4) - 0.055); };
function oklab(cor: string): Tres {
  const [r, g, b] = [1, 3, 5].map((i) => linear(parseInt(cor.slice(i, i + 2), 16) / 255)) as Tres;
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b), m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b),
    s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s];
}
function rgb([L, a, b]: Tres): Tres {
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3, m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3, s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
  return [tela(4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s), tela(-1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s), tela(-0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s)];
}

/** A lista de cores em 1024 passos, misturada em OKLab para o meio do caminho não escurecer. */
export function tabela(paradas: Parada[]): Uint8Array {
  const t = new Uint8Array(4096);
  for (let i = 0; i < 1024; i++) {
    const p = i / 1023;
    let k = paradas.findIndex(([x]) => x >= p);
    if (k < 0) k = paradas.length - 1;
    const [pb, cb] = paradas[k]!, [pa, ca] = paradas[Math.max(0, k - 1)]!;
    const m = pb > pa ? Math.min(1, Math.max(0, (p - pa) / (pb - pa))) : 1;
    if ((m < 0.5 ? ca : cb) === null) continue;
    const a = oklab(ca ?? cb!), b = oklab(cb ?? ca!);
    rgb([0, 1, 2].map((j) => a[j]! + (b[j]! - a[j]!) * m) as Tres).forEach((v, j) => (t[i * 4 + j] = Math.round(v)));
    t[i * 4 + 3] = 255;
  }
  return t;
}
