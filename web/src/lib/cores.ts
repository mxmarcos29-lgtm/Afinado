export const CREME = "#fff0dc", LARANJA = "#ff8f2b", VERMELHO = "#e8382c", AZUL = "#1f4bff", TINTA = "#07080f";
/** Lugar na lista, de 0 a 1, e a cor que fica inteira ali. Cor nula é transparente. */
export type Parada = [lugar: number, cor: string | null];
/** As faixas da casa, da borda escura para dentro. */
export const FAIXAS: Parada[] = [TINTA, AZUL, CREME, LARANJA, VERMELHO, TINTA].map((c, i) => [i / 5, c]);
