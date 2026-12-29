<script lang="ts">
  import Check from "@lucide/svelte/icons/check";
  import ChevronRight from "@lucide/svelte/icons/chevron-right";
  import Plus from "@lucide/svelte/icons/plus";
  import Search from "@lucide/svelte/icons/search";
  import { onDestroy, untrack } from "svelte";
  import { SvelteMap } from "svelte/reactivity";
  import { api, ler, tempo, type Musica, type Video } from "../lib/api";
  import { recados } from "../lib/rota.svelte";
  import { BuscaYoutube } from "../lib/youtube.svelte";
  import Confirmar from "../partes/Confirmar.svelte";
  import Esqueleto from "../partes/Esqueleto.svelte";
  import Folha from "../partes/Folha.svelte";
  import LinhaMusica from "../partes/Musica.svelte";

  type Detalhe = Musica & { titulo_video: string; canal: string; texto: string };
  type Candidata = { id: number; titulo: string; artista: string; album: string; duracao: number; sincronizada: boolean; texto: string };
  let busca = $state(""), filtrada = $state(""), musicas = $state.raw<Musica[] | null>(null);
  const yt = new BuscaYoutube();
  /** Vídeos adicionados nesta busca. Ficam onde estavam, só com a marca trocada, para a lista não andar sob o cursor. */
  const novas = new SvelteMap<string, number>();
  const guardadas = $derived(musicas?.filter((x) => !novas.has(x.video)) ?? []);
  const online = $derived(yt.videos.filter((v) => !guardadas.some((x) => x.video === v.video)));
  let folha = $state<"" | "links" | "musica">(""), links = $state("");
  let m = $state.raw<Detalhe | null>(null), texto = $state(""), candidatas = $state.raw<Candidata[] | null>(null), buscaLetra = $state("");

  async function ver() {
    const q = busca.trim();
    const r = await ler<{ musicas: Musica[] }>(`/musicas?limite=300&busca=${encodeURIComponent(q)}`);
    if (q !== busca.trim()) return;
    musicas = r.musicas;
    filtrada = q;
  }
  $effect(() => {
    const q = busca.trim();
    untrack(() => novas.clear());
    const a = setTimeout(() => recados.tentar(ver), 150), b = q.length >= 3 ? setTimeout(() => yt.procurar(q), 800) : 0;
    if (!q) yt.limpar();
    return () => { clearTimeout(a); clearTimeout(b); };
  });
  const daqui = (v: Video) => v.musica ?? novas.get(v.video);
  async function guardar(v: Video) {
    if (novas.has(v.video)) return;
    novas.set(v.video, 0); // marca na hora e desmarca se o servidor recusar
    const deu = await recados.tentar(async () => {
      const r = await api<{ musicas: number[] }>("POST", "/musicas", { videos: [{ video: v.video, titulo: v.titulo, canal: v.canal }] });
      const id = r.musicas[0]!;
      if (novas.has(v.video)) novas.set(v.video, id);
      recados.dizer("Música adicionada.", false, { nome: "Desfazer", fazer: () => recados.tentar(async () => { await api("DELETE", `/musicas/${id}`); novas.delete(v.video); await ver(); }) });
      await ver();
    });
    if (!deu && !novas.get(v.video)) novas.delete(v.video);
  }
  const relogio = setInterval(() => { if (!document.hidden && musicas?.some((x) => !["pronta", "erro"].includes(x.estado))) ver().catch(() => {}); }, 3000);
  onDestroy(() => clearInterval(relogio));

  const adicionar = () => recados.tentar(async () => {
    const r = await api<{ musicas: number[]; ruins: string[] }>("POST", "/musicas", { links: links.split(/\s+/).filter(Boolean) });
    recados.dizer(`${r.musicas.length === 1 ? "1 música adicionada." : `${r.musicas.length} músicas adicionadas.`}${r.ruins.length ? " Os links que ficaram não são de vídeos do YouTube." : ""}`, r.ruins.length > 0);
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
    if (await recados.tentar(() => api("DELETE", `/musicas/${m!.id}`), "Apagada.")) {
      novas.delete(m!.video);
      yt.videos = yt.videos.map((v) => (v.video === m!.video ? { ...v, musica: null } : v));
      folha = "";
      await ver();
    }
  }
</script>

<div class="topo"><h1>Músicas</h1><button class="botao" onclick={() => (folha = "links")}><Plus size={20} /> Adicionar links</button></div>
<form class="busca" role="search" onsubmit={(e) => { e.preventDefault(); yt.procurar(busca); }}>
  <Search size={20} /><input type="search" bind:value={busca} placeholder="Música, artista ou link do YouTube" aria-label="Buscar música" enterkeyhint="search" autocomplete="off" />
</form>
{#if !musicas}<Esqueleto />
{:else}
{#if guardadas.length}<section>
  <ul>{#each guardadas as x (x.id)}<li><LinhaMusica m={x} clicar={() => abrir(x.id)}>
    {#snippet fim()}{#if x.estado === "pronta" && !x.letra_fonte}<span class="pequeno alerta">Sem letra</span>{:else if x.estado === "pronta" && x.certeza !== null && x.certeza < 0.5}<span class="pequeno alerta">Conferir a letra</span>{/if}<ChevronRight size={20} />{/snippet}
  </LinhaMusica></li>{/each}</ul>
</section>{:else if !busca.trim()}<p class="fraco">Busque uma música para adicionar. As pedidas nos eventos também ficam aqui.</p>{/if}
<!-- Entra depois da biblioteca filtrada, para não subir sob o cursor quando ela encolhe. -->
{#if busca.trim().length >= 3 && filtrada.length >= 3}<section>
  <h2>No YouTube</h2>
  {#if yt.falha}<p>{yt.falha} <button class="botao" onclick={() => yt.procurar(busca)}>Buscar de novo</button></p>
  {:else if yt.esperando(busca)}<Esqueleto linhas={4} />
  {:else if !online.length}<p class="fraco">Nada novo com esse nome. Tente só o título ou só o artista.</p>
  {:else}<ul>{#each online as v (v.video)}
    <li><LinhaMusica {v} clicar={() => { const id = daqui(v); if (id) abrir(id); else guardar(v); }}>
      {#snippet fim()}<span class={["mais", { feito: daqui(v) !== undefined }]}>{#if daqui(v) === undefined}<Plus size={24} />{:else}<Check size={20} /><span class="so-leitor">Na biblioteca</span>{/if}</span>{/snippet}
    </LinhaMusica></li>
  {/each}</ul>{/if}
</section>{/if}
{/if}

{#if folha === "links"}
  <Folha titulo="Links do YouTube" fechar={() => (folha = "")}>
    <form onsubmit={(e) => { e.preventDefault(); adicionar(); }}>
      <label class="campo"><span>Um link por linha</span><!-- svelte-ignore a11y_autofocus --><textarea rows="8" autofocus bind:value={links} placeholder="https://www.youtube.com/watch?v=…"></textarea></label>
      <button class="botao forte" disabled={!links.trim()}>Adicionar músicas</button>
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
    <section>
      <h3>Letra</h3>
      <textarea rows="10" bind:value={texto} aria-label="Letra da música" placeholder="Cole a letra aqui, com um verso por linha"></textarea>
      <button class="botao" disabled={!texto.trim() || texto === m.texto} onclick={() => usar(texto, "Colada")}>Usar esta letra</button>
    </section>
    <section>
      <h3>Letras da internet</h3>
      <form class="lado" onsubmit={(e) => { e.preventDefault(); procurar(); }}><input bind:value={buscaLetra} placeholder="{m.titulo} {m.artista}" aria-label="Buscar letra" /><button class="botao">Buscar letra</button></form>
      {#if candidatas}{#if candidatas.length}<ul>{#each candidatas as c (c.id)}
        <li><button class="cand toda" onclick={() => usar(c.texto, "LRCLIB")}><span><strong>{c.titulo}</strong> <span class="fraco">{c.artista}, {tempo(c.duracao)}{c.sincronizada ? "" : ", sem tempos"}</span><br /><span class="pequeno fraco corta">{c.texto.replace(/\[[^\]]*\]/g, "").trim().split("\n").filter(Boolean).slice(0, 2).join(" / ")}</span></span><b>Usar</b></button></li>
      {/each}</ul>{:else}<p class="fraco">Nenhuma letra encontrada.</p>{/if}{/if}
    </section>
    <div class="lado"><a class="botao" href="https://www.youtube.com/watch?v={m.video}" target="_blank" rel="noreferrer">Abrir no YouTube</a><button class="botao" onclick={refazer}>Preparar de novo</button>
      <Confirmar acao="Apagar música" aviso="Ela sai da biblioteca e das filas." fazer={apagar} /></div>
  </Folha>
{/if}

<style>
  .topo { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 16px; }
  .busca { position: relative; margin-bottom: 24px; }
  .busca > :global(svg) { position: absolute; left: 16px; top: 14px; color: var(--fraco); pointer-events: none; }
  .busca input { padding-left: 48px; }
  section + section { margin-top: 24px; }
  .mais { display: grid; place-items: center; width: 40px; height: 40px; flex: none; border-radius: 99px; background: var(--mais); }
  .feito { background: var(--azul); color: #fff; }
  li :global(.linha > svg) { color: var(--fraco); flex: none; }
  .alerta { color: var(--erro); flex: none; }
  .erro { color: var(--erro); }
  form, section { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; }
  section .botao { justify-self: start; }
  .dois { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 16px; align-items: end; }
  .lado { display: flex; gap: 8px; flex-wrap: wrap; }
  form.lado { flex-wrap: nowrap; }
  .cand { display: flex; justify-content: space-between; align-items: center; gap: 16px; }
  .cand > span { min-width: 0; }
  .cand .corta { display: block; }
</style>
