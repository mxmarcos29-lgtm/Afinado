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

class Recados {
  lista = $state<{ id: number; texto: string; ruim: boolean }[]>([]);
  #n = 0;
  dizer(texto: string, ruim = false) {
    const id = ++this.#n;
    this.lista.push({ id, texto, ruim });
    setTimeout(() => (this.lista = this.lista.filter((x) => x.id !== id)), ruim ? 6000 : 3000);
  }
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
