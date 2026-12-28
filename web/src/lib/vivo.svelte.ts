import type { Estado, Tocando } from "./api";

export interface Comando { acao: string; valor: number | null }
/** O que o celular de quem canta manda: hora dele e pares [há quantos ms, altura]. */
export interface Canto { t: number; v: [number, number | null][] }

/** Estado do evento em tempo real, com reconexão. */
export class Vivo {
  estado = $state.raw<Estado | null>(null);
  tocando = $state.raw<Tocando | null>(null);
  ligado = $state(false);
  expulso = $state(false);
  #ws: WebSocket | null = null;
  #fim = false;
  #espera = 500;
  #t = 0;

  constructor(private evento: number, private palco = false, private comando?: (c: Comando) => void, private canto?: (c: Canto) => void) {
    this.#abrir();
    document.addEventListener("visibilitychange", this.#voltou);
  }

  #voltou = () => {
    if (!document.hidden && this.#ws?.readyState !== WebSocket.OPEN && this.#ws?.readyState !== WebSocket.CONNECTING) {
      clearTimeout(this.#t);
      this.#abrir();
    }
  };

  #abrir() {
    if (this.#fim) return;
    const w = new WebSocket(`${location.origin.replace(/^http/, "ws")}/ws/${this.evento}${this.palco ? "?palco=1" : ""}`);
    this.#ws = w;
    w.onopen = () => { this.ligado = true; this.#espera = 500; };
    w.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.tipo === "estado") { m.fila ??= []; m.notas ??= []; this.estado = m; this.tocando = m.palco; }
      else if (m.tipo === "tocando") this.tocando = m;
      else if (m.tipo === "controle") this.comando?.(m);
      else if (m.tipo === "canto") this.canto?.(m);
    };
    w.onclose = (e) => {
      if (this.#ws !== w) return;
      this.ligado = false;
      if (e.code === 4401 || e.code === 1008) { this.expulso = true; return; }
      this.#t = window.setTimeout(() => this.#abrir(), this.#espera);
      this.#espera = Math.min(8000, this.#espera * 1.7);
    };
  }

  contar(d: Partial<Tocando>) { this.#mandar({ tipo: "tocando", ...d }); }
  cantar(c: Canto) { this.#mandar({ tipo: "canto", ...c }); }
  #mandar(d: object) {
    if (this.#ws?.readyState === WebSocket.OPEN) this.#ws.send(JSON.stringify(d));
  }

  fechar() {
    this.#fim = true;
    clearTimeout(this.#t);
    document.removeEventListener("visibilitychange", this.#voltou);
    this.#ws?.close();
  }
}
