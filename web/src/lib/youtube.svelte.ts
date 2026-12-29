import { ler, type Video } from "./api";

/** A busca no YouTube, igual para o convidado e para o anfitrião. */
export class BuscaYoutube {
  videos = $state.raw<Video[]>([]);
  falha = $state("");
  buscada = $state("");
  #indo = $state(false);

  /** Falta resposta para o que está escrito agora. */
  esperando(texto: string) { return this.#indo || this.buscada !== texto.trim(); }

  async procurar(texto: string) {
    const q = texto.trim();
    if (q.length < 2 || (q === this.buscada && !this.falha)) return;
    this.buscada = q;
    this.#indo = true;
    this.falha = "";
    this.videos = [];
    try {
      const r = await ler<{ videos: Video[] }>(`/youtube?busca=${encodeURIComponent(q)}`);
      if (q === this.buscada) this.videos = r.videos;
    } catch (x) {
      if (q === this.buscada) this.falha = (x as Error).message;
    }
    if (q === this.buscada) this.#indo = false;
  }
  limpar() { this.videos = []; this.buscada = ""; this.#indo = false; this.falha = ""; }
}
