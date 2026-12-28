export type EstadoMusica = "baixando" | "letra" | "fila" | "processando" | "pronta" | "erro";
export interface Musica {
  id: number; video: string; titulo: string; artista: string; duracao: number; estado: EstadoMusica; etapa: string;
  progresso: number; erro: string | null; tocavel: number; separada: number; tem_video: number; tem_notas: number;
  lingua: string; letra_fonte: string | null; certeza: number | null; atraso: number; ganho: number; versao: number;
}
export interface Pedido {
  id: number; musica: number | null; convidado: number | null; cantor: string; estado: "pendente" | "espera" | "cantando";
  video: string | null; titulo: string | null; dados: Musica | null;
}
export interface Evento {
  id: number; codigo: string; nome: string; data: string | null; estado: "aberto" | "ao_vivo" | "encerrado";
  max_por_pessoa: number; aprovar: number; rodizio: number; pedidos?: number; convidados?: number;
}
export interface NotaDada { id: number; cantor: string; nota: number; titulo: string; artista: string }
export interface Tocando {
  pedido: number | null; tempo: number; duracao: number; tocando: boolean; voz: number; instrumental: number; tom: number;
  mic?: "palco" | "celular";
}
export interface Estado { evento: Evento | null; fila: Pedido[]; notas: NotaDada[]; cantadas: number; palco: Tocando | null; pc: boolean }
export type Palavra = [texto: string, ini: number, fim: number];
export interface Verso { ini: number; fim: number; certeza: number | null; palavras: Palavra[] }
export interface Letra { fonte: string; estimada: boolean; linhas: Verso[] }
export type NotaMusical = [ini: number, fim: number, midi: number];
export interface DadosPalco { musica: Musica; letra: Letra | null; notas: NotaMusical[]; video: string | null }
export interface Eu { papel: "admin" | "convidado" | null; nome?: string; evento?: number | null; convidado?: number | null }
export interface Video { video: string; titulo: string; canal: string; duracao: number; karaoke: boolean; musica: number | null }

export class Erro extends Error {
  constructor(msg: string, public status: number) { super(msg); }
}

export async function api<T = { ok: true }>(metodo: string, caminho: string, corpo?: unknown): Promise<T> {
  let r: Response;
  try {
    r = await fetch("/api" + caminho, {
      method: metodo,
      headers: corpo === undefined ? {} : { "Content-Type": "application/json" },
      body: corpo === undefined ? undefined : JSON.stringify(corpo),
    });
  } catch {
    throw new Erro("Sem conexão com a Cantoria. Confira sua internet.", 0);
  }
  if (!r.ok) {
    const d = await r.json().catch(() => null);
    throw new Erro(typeof d?.detail === "string" ? d.detail : "Não deu certo. Tente de novo.", r.status);
  }
  return r.json();
}
export const ler = <T>(c: string) => api<T>("GET", c);

export const capa = (m: Pick<Musica, "id" | "video" | "tocavel"> | { video: string }) =>
  "tocavel" in m && m.tocavel ? `/midia/${m.id}/capa.jpg` : `https://i.ytimg.com/vi/${m.video}/mqdefault.jpg`;
export const tempo = (s: number) => {
  s = Math.max(0, Math.round(s));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};
export const dia = (d: string | null) =>
  d ? new Date(d.length > 10 ? d : d + "T12:00").toLocaleDateString("pt-BR", { weekday: "long", day: "numeric", month: "long" }) : "";
export const virgula = (n: number) => n.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
export const tomTexto = (n: number) => (n === 0 ? "Original" : n > 0 ? `+${n}` : `−${-n}`);

export function situacao(m: Musica | null): { texto: string; tom: "ok" | "anda" | "erro" } {
  if (!m) return { texto: "Esperando aprovação", tom: "anda" };
  if (m.estado === "erro") return { texto: m.erro ?? "Falhou", tom: "erro" };
  if (m.estado === "pronta") return { texto: "Pronta", tom: "ok" };
  const p = m.progresso > 0 ? ` ${Math.round(m.progresso * 100)}%` : "";
  return { texto: (m.etapa || "Na fila") + p, tom: "anda" };
}
