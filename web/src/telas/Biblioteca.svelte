<script lang="ts">
  import Plus from "@lucide/svelte/icons/plus";
  import { onDestroy } from "svelte";
  import { api, ler, tempo, type Musica } from "../lib/api";
  import { recados } from "../lib/rota.svelte";
  import Folha from "../partes/Folha.svelte";
  import LinhaMusica from "../partes/Musica.svelte";

  type Detalhe = Musica & { titulo_video: string; canal: string; texto: string };
  type Candidata = { id: number; titulo: string; artista: string; album: string; duracao: number; sincronizada: boolean; texto: string };
  let busca = $state(""), musicas = $state.raw<Musica[] | null>(null), total = $state(0);
  let folha = $state<"" | "links" | "musica">(""), links = $state("");
  let m = $state.raw<Detalhe | null>(null), texto = $state(""), candidatas = $state.raw<Candidata[] | null>(null), buscaLetra = $state("");

  async function ver() {
    const r = await ler<{ total: number; musicas: Musica[] }>(`/musicas?limite=300&busca=${encodeURIComponent(busca)}`);
    musicas = r.musicas;
    total = r.total;
  }
  $effect(() => { void busca; const t = setTimeout(() => recados.tentar(ver), 150); return () => clearTimeout(t); });
  const relogio = setInterval(() => { if (!document.hidden && musicas?.some((x) => !["pronta", "erro"].includes(x.estado))) ver().catch(() => {}); }, 3000);
  onDestroy(() => clearInterval(relogio));

  const adicionar = () => recados.tentar(async () => {
    const r = await api<{ musicas: number[]; ruins: string[] }>("POST", "/musicas", { links: links.split(/\s+/).filter(Boolean) });
    recados.dizer(r.ruins.length ? `${r.musicas.length} adicionadas. ${r.ruins.length} links não são de vídeos do YouTube.` : `${r.musicas.length} adicionadas.`, r.ruins.length > 0);
    links = r.ruins.join("\n");
    if (!links) folha = "";
    await ver();
  });
  const abrir = (id: number) => recados.tentar(async () => { m = await ler(`/musicas/${id}`); texto = m!.texto; candidatas = null; buscaLetra = ""; folha = "musica"; });
  const mudar = (v: Partial<Musica>) => recados.tentar(async () => { await api("PATCH", `/musicas/${m!.id}`, v); m = { ...m!, ...v }; await ver(); }, "Salvo.");
  const procurar = () => recados.tentar(async () => { candidatas = await ler(`/musicas/${m!.id}/letras?busca=${encodeURIComponent(buscaLetra)}`); });
  const usar = (t: string, fonte: string) => recados.tentar(async () => { await api("PUT", `/musicas/${m!.id}/letra`, { texto: t, fonte }); folha = ""; await ver(); }, "Letra trocada. O PC vai sincronizar de novo.");
  const refazer = () => recados.tentar(async () => { await api("POST", `/musicas/${m!.id}/refazer`); folha = ""; await ver(); }, "A música vai ser preparada de novo.");
  async function apagar() {
    if (confirm(`Apagar "${m!.titulo}"? Ela sai também das filas.`) && await recados.tentar(() => api("DELETE", `/musicas/${m!.id}`), "Apagada.")) { folha = ""; await ver(); }
  }
</script>

<div class="topo"><h1>Músicas</h1><button class="botao forte" onclick={() => (folha = "links")}><Plus size={20} /> Adicionar links</button></div>
<input type="search" bind:value={busca} placeholder="Título ou artista" aria-label="Buscar na biblioteca" />
{#if musicas?.length}
  <p class="fraco pequeno conta num">{total} {total === 1 ? "música" : "músicas"}</p>
  <ul>{#each musicas as x (x.id)}<LinhaMusica m={x} clicar={() => abrir(x.id)}>
    {#snippet acoes()}{#if x.estado === "pronta" && !x.letra_fonte}<span class="pequeno alerta">Sem letra</span>{:else if x.estado === "pronta" && x.certeza !== null && x.certeza < 0.5}<span class="pequeno alerta">Conferir a letra</span>{/if}{/snippet}
  </LinhaMusica>{/each}</ul>
{:else if musicas}<p class="fraco vazio">{busca ? "Nada com esse nome." : "As músicas pedidas nos eventos ficam guardadas aqui, prontas para a próxima vez."}</p>{/if}

{#if folha === "links"}
  <Folha titulo="Adicionar do YouTube" fechar={() => (folha = "")}>
    <form onsubmit={(e) => { e.preventDefault(); adicionar(); }}>
      <label class="campo"><span>Um link por linha</span><textarea rows="8" bind:value={links} placeholder="https://www.youtube.com/watch?v=…"></textarea></label>
      <button class="botao forte" disabled={!links.trim()}>Adicionar</button>
    </form>
  </Folha>
{:else if folha === "musica" && m}
  <Folha titulo={m.titulo} fechar={() => (folha = "")} larga>
    {#if m.erro}<p class="erro">{m.erro}</p>{/if}
    <div class="dois">
      <label class="campo"><span>Título</span><input value={m.titulo} onchange={(e) => mudar({ titulo: e.currentTarget.value })} /></label>
      <label class="campo"><span>Artista</span><input value={m.artista} onchange={(e) => mudar({ artista: e.currentTarget.value })} /></label>
      <label class="campo"><span>Atrasar a letra, em segundos (negativo adianta)</span><input type="number" step="0.1" min="-30" max="30" value={m.atraso} onchange={(e) => mudar({ atraso: +e.currentTarget.value || 0 })} /></label>
      <label class="campo"><span>Volume, em dB</span><input type="number" step="0.5" min="-20" max="12" value={m.ganho} onchange={(e) => mudar({ ganho: +e.currentTarget.value || 0 })} /></label>
    </div>
    <p class="pequeno fraco">Vídeo: <a href="https://www.youtube.com/watch?v={m.video}" target="_blank" rel="noreferrer">{m.titulo_video}</a>{#if m.letra_fonte}. Letra: {m.letra_fonte}{#if m.certeza !== null}, certeza de {Math.round(m.certeza * 100)}%{/if}{/if}.</p>
    <section>
      <h3>Letra</h3>
      <textarea rows="10" bind:value={texto} aria-label="Letra da música" placeholder="Cole a letra aqui, com um verso por linha"></textarea>
      <button class="botao" disabled={!texto.trim() || texto === m.texto} onclick={() => usar(texto, "Colada")}>Usar esta letra</button>
    </section>
    <section>
      <h3>Outra letra da internet</h3>
      <form class="lado" onsubmit={(e) => { e.preventDefault(); procurar(); }}><input bind:value={buscaLetra} placeholder="{m.titulo} {m.artista}" aria-label="Buscar letra" /><button class="botao">Buscar</button></form>
      {#if candidatas}{#if candidatas.length}<ul>{#each candidatas as c (c.id)}
        <li class="cand"><span><strong>{c.titulo}</strong> <span class="fraco">{c.artista}, {tempo(c.duracao)}{c.sincronizada ? "" : ", sem tempos"}</span><br /><span class="pequeno fraco corta">{c.texto.replace(/\[[^\]]*\]/g, "").trim().split("\n").filter(Boolean).slice(0, 2).join(" / ")}</span></span>
          <button class="botao" onclick={() => usar(c.texto, "LRCLIB")}>Usar</button></li>
      {/each}</ul>{:else}<p class="fraco">Nenhuma letra encontrada.</p>{/if}{/if}
    </section>
    <div class="lado"><button class="botao" onclick={refazer}>Preparar de novo</button><button class="botao perigo" onclick={apagar}>Apagar música</button></div>
  </Folha>
{/if}

<style>
  .topo { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 20px; }
  .conta { margin: 16px 0 4px; }
  .vazio { padding: 32px 0; }
  .alerta { color: var(--manga); flex: none; }
  .erro { color: var(--erro); }
  form, section { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; }
  section .botao { justify-self: start; }
  .dois { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 16px; align-items: end; }
  .lado { display: flex; gap: 8px; flex-wrap: wrap; }
  form.lado { flex-wrap: nowrap; }
  .cand { display: flex; justify-content: space-between; align-items: center; gap: 16px; padding: 10px 0; }
  .cand > span { min-width: 0; }
  .cand .corta { display: block; }
</style>
