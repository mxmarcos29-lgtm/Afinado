class Rota {
  caminho = $state(location.pathname);
  constructor() { addEventListener("popstate", () => (this.caminho = location.pathname)); }
  ir(c: string, trocar = false) {
    if (c === this.caminho) return;
    history[trocar ? "replaceState" : "pushState"](null, "", c);
    this.caminho = c;
    scrollTo(0, 0);
  }
}
export const rota = new Rota();

interface Acao { nome: string; fazer: () => void }
class Recados {
  lista = $state<{ id: number; texto: string; ruim: boolean; acao?: Acao }[]>([]);
  segura = false; // cursor ou foco em cima: não some
  #n = 0;
  dizer(texto: string, ruim = false, acao?: Acao) {
    const id = ++this.#n;
    this.lista = [...this.lista.slice(-2), { id, texto, ruim, acao }];
    const vai = () => (this.segura ? setTimeout(vai, 1000) : this.tirar(id));
    setTimeout(vai, ruim || acao ? 6000 : 3000);
  }
  tirar(id: number) { this.lista = this.lista.filter((x) => x.id !== id); }
  /** Roda e mostra o erro, se houver. Devolve se deu certo. */
  async tentar(f: () => Promise<unknown>, certo = ""): Promise<boolean> {
    try {
      await f();
      if (certo) this.dizer(certo);
      return true;
    } catch (e) {
      this.dizer(e instanceof Error ? e.message : String(e), true);
      return false;
    }
  }
}
export const recados = new Recados();
