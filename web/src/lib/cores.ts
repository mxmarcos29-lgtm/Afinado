export const CREME = "#fff0dc", LARANJA = "#ff8f2b", VERMELHO = "#e8382c", AZUL = "#1f4bff", TINTA = "#07080f";
type Paradas = [number, string | null][];
/** De fora para dentro, como no cartaz: creme, azul, tinta, vermelho, laranja, creme. */
export const CARTAZ: Paradas = [[0.02, CREME], [0.17, AZUL], [0.27, TINTA], [0.36, VERMELHO], [0.52, LARANJA], [0.78, CREME]];
export const NOITE: Paradas = [[0, TINTA], [0.1, AZUL], [0.2, TINTA], [0.28, VERMELHO], [0.38, LARANJA], [0.6, LARANJA], [0.85, CREME]];
export const BRASA: Paradas = [[0, CREME], [0.3, LARANJA], [0.8, LARANJA], [1, VERMELHO]];
