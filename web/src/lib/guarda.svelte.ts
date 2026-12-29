import { SvelteSet } from "svelte/reactivity";
import { ler, type DadosPalco, type Musica } from "./api";

const NOME = "cantoria-musicas";
const inteira = (m: Pick<Musica, "id" | "versao">) => `${m.id}/${m.versao}`;
/** Com versão no endereço: música preparada de novo não toca o arquivo velho. */
export const arquivo = (m: Pick<Musica, "id" | "versao">, nome: string) => `/midia/${m.id}/${nome}?v=${m.versao}`;

/** Músicas guardadas neste computador, para o palco tocar longe do NAS sem esperar a internet. Só existe em https ou no próprio PC. */
export class Guarda {
  readonly pode = "caches" in globalThis;
  /** As que têm tudo aqui, por música e versão. */
  #tem = new SvelteSet<string>();
  /** Andamento do download pedido pelo botão. */
  baixando = $state.raw<{ titulo: string; n: number; total: number } | null>(null);
  parte = $state(0);
  falha = $state("");
  bytes = $state(0);
  #para: AbortController | null = null;
  #adianta: AbortController | null = null;
  /** Vieram sozinhas para a vez seguinte: saem depois de cantadas, para não encher o disco. */
  #soltas = new Map<string, number>();
  #indo = new Map<string, Promise<void>>();
  readonly pronta: Promise<void>;

  constructor() { this.pronta = this.pode ? this.#ver().catch(() => {}) : Promise.resolve(); }

  tem(m: Pick<Musica, "id" | "versao">) { return this.#tem.has(inteira(m)); }

  async #ver() {
    const c = await caches.open(NOME);
    let bytes = 0;
    this.#tem.clear();
    for (const r of await c.keys()) {
      const u = new URL(r.url), x = await c.match(r);
      bytes += Number(x?.headers.get("content-length")) || 0;
      if (u.pathname.startsWith("/inteira/")) this.#tem.add(u.pathname.slice(9));
    }
    this.bytes = bytes;
  }

  /** O arquivo guardado ou, se não houver, o do NAS. */
  async pegar(url: string): Promise<Response> {
    return (this.pode && (await caches.match(url, { cacheName: NOME, ignoreVary: true }).catch(() => undefined))) || fetch(url);
  }
  /** O vídeo guardado vira um endereço local, que precisa ser solto com URL.revokeObjectURL. */
  async video(m: Musica, nome: string): Promise<string> {
    const r = this.pode && this.tem(m) ? await caches.match(arquivo(m, nome), { cacheName: NOME, ignoreVary: true }).catch(() => undefined) : undefined;
    return r ? URL.createObjectURL(await r.blob()) : `/midia/${m.id}/${nome}`;
  }

  /** Tira uma música; com versão, só o que for de outra. */
  async #tirar(id: number, menos?: number) {
    const c = await caches.open(NOME);
    for (const r of await c.keys()) {
      const u = new URL(r.url), desta = u.pathname.startsWith(`/midia/${id}/`) || u.pathname.startsWith(`/inteira/${id}/`);
      if (desta && (menos === undefined || (u.search !== `?v=${menos}` && !u.pathname.endsWith(`/${menos}`)))) await c.delete(r);
    }
  }

  async #baixar(m: Musica, sinal: AbortSignal, andar: (x: number) => void) {
    const c = await caches.open(NOME), d = await ler<DadosPalco>(`/musicas/${m.id}/palco`), v = d.musica;
    const nomes = [...(v.separada ? ["voz.ogg", "instrumental.ogg"] : ["original.ogg"]), ...(d.video ? [d.video] : [])];
    await this.#tirar(m.id, v.versao);
    for (const [i, nome] of nomes.entries()) {
      const url = arquivo(v, nome);
      if (!(await c.match(url, { ignoreVary: true }))) {
        // Meio minuto sem chegar nada é ligação morta: desiste e tenta de novo.
        const morta = new AbortController(), adiar = () => { clearTimeout(t); t = setTimeout(() => morta.abort(new TypeError("O download parou no meio.")), 30_000); };
        let t = 0 as unknown as ReturnType<typeof setTimeout>;
        adiar();
        try {
          // Sem a cópia do próprio navegador, que ocuparia o disco em dobro.
          const r = await fetch(url, { cache: "no-store", signal: AbortSignal.any([sinal, morta.signal]) });
          if (!r.ok || !r.body) throw new Error("O NAS não entregou a música.");
          const total = Number(r.headers.get("content-length")) || 0;
          let veio = 0;
          const conta = new TransformStream<Uint8Array, Uint8Array>({
            transform(p, saida) { adiar(); veio += p.length; if (total) andar((i + veio / total) / nomes.length); saida.enqueue(p); },
            flush() { if (total && veio !== total) throw new TypeError("O download parou no meio."); },
          });
          // Só entra na guarda quando chega inteiro.
          await c.put(url, new Response(r.body.pipeThrough(conta), { headers: { "Content-Type": r.headers.get("content-type") ?? "", "Content-Length": String(total) } }));
        } finally { clearTimeout(t); }
      }
      andar((i + 1) / nomes.length);
    }
    await c.put(`/inteira/${inteira(v)}`, new Response(null));
    await this.#ver();
  }
  /** O botão e a próxima da fila podem querer a mesma música ao mesmo tempo. */
  #uma(m: Musica, sinal: AbortSignal, andar: (x: number) => void = () => {}): Promise<void> {
    const k = inteira(m);
    let p = this.#indo.get(k);
    if (!p) {
      p = this.#baixar(m, sinal, andar).finally(() => this.#indo.delete(k));
      this.#indo.set(k, p);
    }
    return p;
  }

  async baixar(ms: Musica[]) {
    if (!this.pode || this.baixando) return;
    const para = (this.#para = new AbortController());
    this.falha = "";
    this.parte = 0;
    this.baixando = { titulo: "", n: 1, total: ms.length };
    this.#adianta?.abort();
    await Promise.allSettled([this.pronta, ...this.#indo.values()]);
    for (const m of ms) this.#soltas.delete(inteira(m));
    const faltam = ms.filter((m) => !this.tem(m));
    await navigator.storage?.persist?.().catch(() => false); // pede para o navegador não apagar sozinho
    const tela = await navigator.wakeLock?.request("screen").catch(() => null);
    try {
      for (const m of faltam) {
        this.parte = 0;
        this.baixando = { titulo: m.titulo, n: ms.length - faltam.length + faltam.indexOf(m) + 1, total: ms.length };
        for (let vez = 1; ; vez++) {
          try { await this.#uma(m, para.signal, (x) => (this.parte = x)); break; } catch (e) {
            if (para.signal.aborted || vez === 3 || (e as Error).name === "QuotaExceededError") throw e;
            await new Promise((r) => setTimeout(r, 2000 * vez));
          }
        }
      }
    } catch (e) {
      if (!para.signal.aborted)
        this.falha = (e as Error).name === "QuotaExceededError" ? "Acabou o espaço neste computador." : "O download parou. Toque de novo para continuar de onde estava.";
    } finally {
      this.baixando = null;
      void tela?.release();
    }
  }
  parar() { this.#para?.abort(); this.#adianta?.abort(); }

  /** Durante a festa: a próxima da fila já vem chegando. Se não der, ela é buscada na hora. */
  async adiantar(m: Musica, atual?: Musica) {
    if (!this.pode || this.baixando || this.#indo.size) return;
    await this.pronta;
    for (const [k, id] of this.#soltas) if (id !== m.id && id !== atual?.id) { this.#soltas.delete(k); await this.#tirar(id); this.#tem.delete(k); }
    if (this.tem(m) || this.baixando || this.#indo.size) return;
    this.#adianta = new AbortController();
    this.#soltas.set(inteira(m), m.id);
    await this.#uma(m, this.#adianta.signal).catch(() => {});
  }

  async apagar() {
    this.parar();
    await Promise.allSettled(this.#indo.values());
    this.#soltas.clear();
    await caches.delete(NOME);
    await this.#ver();
  }
}
export const guarda = new Guarda();
