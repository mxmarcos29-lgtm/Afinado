<script lang="ts">
  import Check from "@lucide/svelte/icons/check";
  import ChevronRight from "@lucide/svelte/icons/chevron-right";
  import ListMusic from "@lucide/svelte/icons/list-music";
  import Minus from "@lucide/svelte/icons/minus";
  import Music from "@lucide/svelte/icons/music";
  import Plus from "@lucide/svelte/icons/plus";
  import Search from "@lucide/svelte/icons/search";
  import Trophy from "@lucide/svelte/icons/trophy";
  import User from "@lucide/svelte/icons/user-round";
  import { onDestroy } from "svelte";
  import { fade } from "svelte/transition";
  import { flip } from "svelte/animate";
  import { SvelteSet } from "svelte/reactivity";
  import { api, capa, dia, ler, tempo, tomTexto, virgula, type Eu, type Musica, type Pedido, type Video } from "../lib/api";
  import { AZUL, BRASA, TINTA } from "../lib/cores";
  import { andando, saindo } from "../lib/mover";
  import { recados, rota } from "../lib/rota.svelte";
  import { Vivo } from "../lib/vivo.svelte";
  import Esqueleto from "../partes/Esqueleto.svelte";
  import Folha from "../partes/Folha.svelte";
  import Grao from "../partes/Grao.svelte";
  import MicCelular from "../partes/MicCelular.svelte";
  import LinhaMusica from "../partes/Musica.svelte";

  let { evento, eu, sair }: { evento: number; eu: Eu; sair: () => Promise<void> } = $props();
  // svelte-ignore state_referenced_locally
  const vivo = new Vivo(evento);
  onDestroy(() => vivo.fechar());
  $effect(() => { if (vivo.expulso) sair(); });

  const e = $derived(vivo.estado?.evento ?? null);
  const fila = $derived(vivo.estado?.fila ?? []);
  const cantando = $derived(fila.find((p) => p.estado === "cantando"));
  const espera = $derived(fila.filter((p) => p.estado === "espera"));
  const minhas = $derived(fila.filter((p) => p.estado !== "cantando" && (eu.papel === "admin" ? !p.convidado : p.convidado === eu.convidado)));
  const minhaVez = $derived(!!cantando && (eu.papel === "admin" ? !cantando.convidado : cantando.convidado === eu.convidado));
  const faltam = $derived(minhas.length ? espera.findIndex((p) => p.id === minhas[0]!.id) + (cantando ? 1 : 0) : -1);

  // Aparece já para quem é a próxima pessoa: dá tempo de liberar o microfone antes de a música começar.
  const souProxima = $derived(!!minhas.length && espera.find((p) => p.dados?.tocavel)?.id === minhas[0]!.id);
  const ofereceMic = $derived(vivo.tocando?.mic === "celular" && !!(minhaVez ? cantando?.dados?.tem_notas : souProxima && minhas[0]!.dados?.tem_notas));

  const palcoAberto = $derived(e?.estado === "ao_vivo" || !!vivo.tocando);
  $effect(() => { if (minhaVez) navigator.vibrate?.([200, 100, 200]); });

  const vezTexto = $derived(faltam < 0 || !palcoAberto ? "" : faltam === 0 ? "Você é a próxima pessoa" : faltam === 1 ? "Falta uma música para a sua vez" : `Faltam ${faltam} músicas para a sua vez`);
  // O que chega na hora (sua vez, quem canta) fica num painel fixo embaixo: a lista nunca pula sob o dedo.
  let doca = $state(0);
  $effect(() => {
    document.documentElement.style.setProperty("--base", `${doca}px`);
    return () => document.documentElement.style.removeProperty("--base");
  });

  let aba = $state<"musicas" | "fila" | "minhas" | "notas">("musicas");
  let busca = $state("");
  let biblioteca = $state.raw<Musica[] | null>(null), videos = $state.raw<Video[]>([]);
  let buscando = $state(false), falhaBusca = $state(""), buscada = $state("");
  let vez = 0, filtrada = $state(""); // o que a biblioteca mostrada já filtrou

  async function filtrar(q: string) {
    const v = ++vez;
    try {
      const r = await ler<{ musicas: Musica[] }>(`/musicas?busca=${encodeURIComponent(q)}`);
      if (v === vez) biblioteca = r.musicas;
    } catch { /* a reconexão tenta de novo */ }
    if (v === vez) filtrada = q;
  }
  async function procurar() {
    const q = busca.trim();
    if (q.length < 2 || (q === buscada && !falhaBusca)) return;
    buscada = q;
    buscando = true;
    falhaBusca = "";
    videos = [];
    try {
      const r = await ler<{ videos: Video[] }>(`/youtube?busca=${encodeURIComponent(q)}`);
      if (q === buscada) videos = r.videos;
    } catch (x) {
      if (q === buscada) falhaBusca = (x as Error).message;
    }
    if (q === buscada) buscando = false;
  }
  $effect(() => {
    const q = busca.trim();
    const a = setTimeout(() => filtrar(q), 150);
    const b = q.length >= 3 ? setTimeout(procurar, 800) : 0;
    if (!q) { videos = []; buscada = ""; buscando = false; falhaBusca = ""; }
    return () => { clearTimeout(a); clearTimeout(b); };
  });
  // Biblioteca acompanha o que vai ficando pronto.
  const prontas = $derived(fila.filter((p) => p.dados?.estado === "pronta").length);
  $effect(() => { void prontas; filtrar(busca.trim()); });

  const online = $derived(videos.filter((v) => !biblioteca?.some((m) => m.video === v.video)));

  type Escolha = { musica?: Musica; video?: Video };
  let escolha = $state.raw<Escolha | null>(null);
  // svelte-ignore state_referenced_locally
  const meuNome = eu.papel === "admin" ? "" : (eu.nome ?? "");
  let cantor = $state(meuNome), enviando = $state(false);
  const v = $derived(escolha?.video), m = $derived(escolha?.musica);
  const meusVideos = $derived(new Set(minhas.map((p) => p.dados?.video ?? p.video)));
  const deOutros = $derived(new Map(fila.filter((p) => p.estado !== "cantando" && !minhas.includes(p)).map((p) => [p.dados?.video ?? p.video, p.cantor])));
  const indo = new SvelteSet<string>();
  const naMinha = (video: string) => meusVideos.has(video) || indo.has(video);
  let trocando = $state.raw<Pedido | null>(null);

  const mandar = (x: Escolha, quem: string) => api<{ id: number; pendente: boolean }>("POST", `/eventos/${evento}/pedidos`,
    { cantor: quem, ...(x.musica ? { musica: x.musica.id } : { video: x.video!.video, titulo: x.video!.titulo, canal: x.video!.canal }) });
  /** Um toque e está na fila: marca na hora e desmarca se o servidor recusar. O anfitrião pede por outras pessoas, então ele escolhe o nome antes. */
  async function tocar(x: Escolha) {
    if (eu.papel === "admin") { escolha = x; cantor = ""; return; }
    const video = (x.musica ?? x.video!).video;
    if (indo.has(video) || meusVideos.has(video)) return;
    indo.add(video);
    await recados.tentar(async () => {
      const r = await mandar(x, meuNome);
      const nome = x.musica?.titulo ?? "Música";
      recados.dizer(r.pendente ? "Pedido enviado. O anfitrião vai aprovar." : `${nome} na fila.`, false,
        { nome: "Desfazer", fazer: () => recados.tentar(() => api("DELETE", `/eventos/${evento}/pedidos/${r.id}`)) });
    });
    indo.delete(video);
  }
  const trocarCantor = async () => {
    if (await recados.tentar(() => api("PATCH", `/eventos/${evento}/pedidos/${trocando!.id}`, { cantor }), "Nome trocado.")) trocando = null;
  };

  async function pedir() {
    if (!escolha) return;
    enviando = true;
    if (await recados.tentar(() => mandar(escolha!, cantor), "Música na fila.")) escolha = null;
    enviando = false;
  }
  const tirar = (p: Pedido) => recados.tentar(() => api("DELETE", `/eventos/${evento}/pedidos/${p.id}`), "Música retirada.").then((deu) => { if (deu) trocando = null; });
  const controle = (acao: string, valor: number) => recados.tentar(() => api("POST", `/eventos/${evento}/controle`, { acao, valor }));
  let saindoDaqui = $state(false);
  const deixar = async () => {
    if (await recados.tentar(() => api("POST", "/sair"))) { await sair(); rota.ir("/"); }
  };
  const ABAS = [["musicas", "Músicas", Music], ["fila", "Fila", ListMusic], ["minhas", "Minhas", User], ["notas", "Notas", Trophy]] as const;
</script>

<div class="tela">
  <header>
    <div class="corta"><h1 class="corta">{#if e}{e.nome}{:else}<span class="osso" style:height="1.04em" style:width="200px"></span>{/if}</h1>{#if e?.data && e.estado === "aberto"}<p class="fraco pequeno">{dia(e.data)}</p>{/if}</div>
    <button class="botao limpo" onclick={() => { if (eu.papel === "admin") rota.ir(`/evento/${evento}`); else saindoDaqui = true; }}>{eu.papel === "admin" ? "Voltar" : "Sair"}</button>
  </header>

  {#if e?.estado === "encerrado"}<p><strong>Evento encerrado</strong></p>{/if}

  {#if aba === "musicas"}
    <form class="busca" role="search" onsubmit={(x) => { x.preventDefault(); procurar(); (document.activeElement as HTMLElement)?.blur(); }}>
      <Search size={20} />
      <input type="search" bind:value={busca} placeholder="Música, artista ou link do YouTube" aria-label="Buscar música" enterkeyhint="search" autocomplete="off" />
    </form>
    {#if !biblioteca}<Esqueleto linhas={6} />
    {:else}
      {#if biblioteca.length}
        <section>
          <h2>Biblioteca</h2>
          <ul>{#each biblioteca as m (m.id)}
            <li><LinhaMusica {m} clicar={() => tocar({ musica: m })}>
              {#snippet fim()}{@render marca(m.video)}{/snippet}
            </LinhaMusica></li>
          {/each}</ul>
        </section>
      {/if}
      <!-- Entra depois da biblioteca filtrada, para não subir sob o dedo quando ela encolhe. -->
      {#if busca.trim().length >= 3 && filtrada.length >= 3}
        <section>
          <h2>No YouTube</h2>
          {#if falhaBusca}<p>{falhaBusca} <button class="botao" onclick={() => procurar()}>Buscar de novo</button></p>
          {:else if buscando || buscada !== busca.trim()}<Esqueleto linhas={4} />
          {:else if !online.length}<p class="fraco">Nada novo com esse nome. Tente só o título ou só o artista.</p>
          {:else}<ul>{#each online as v (v.video)}
            <li><LinhaMusica {v} clicar={() => tocar({ video: v })}>
              {#snippet fim()}{@render marca(v.video)}{/snippet}
            </LinhaMusica></li>
          {/each}</ul>{/if}
        </section>
      {:else if !busca && !biblioteca.length}
        <p class="fraco">Busque a música que você quer cantar.</p>
      {/if}
    {/if}
  {:else if !vivo.estado}<Esqueleto linhas={6} />
  {:else if aba === "fila"}
    {#if cantando}<section><h2>No palco</h2><LinhaMusica m={cantando.dados} quem={cantando.cantor} /></section>{/if}
    <section><h2>Próximas</h2>
      {#if espera.length}<ul>{#each espera as p, i (p.id)}<li out:fade={saindo()} animate:flip={andando()}><LinhaMusica m={p.dados} titulo={p.titulo ?? ""} quem={p.cantor} numero={i + 1} /></li>{/each}</ul>
      {:else}<p class="fraco">A fila está vazia.</p>{/if}
    </section>
  {:else if aba === "minhas"}
    <section><div class="titulo"><h2>Minhas músicas</h2>{#if e && eu.papel !== "admin"}<span class="fraco num">{minhas.length} de {e.max_por_pessoa}</span>{/if}</div>
      {#if minhas.length}
        <ul>{#each minhas as p (p.id)}
          <li out:fade={saindo()} animate:flip={andando()}><LinhaMusica m={p.estado === "pendente" ? null : p.dados} titulo={p.titulo ?? p.dados?.titulo ?? ""} quem={p.cantor === eu.nome ? "" : p.cantor} clicar={() => { trocando = p; cantor = p.cantor; }}>
            {#snippet fim()}<ChevronRight size={20} />{/snippet}
          </LinhaMusica></li>
        {/each}</ul>
      {:else}<p class="fraco">Você ainda não escolheu nenhuma música.</p><button class="botao forte" onclick={() => (aba = "musicas")}>Escolher músicas</button>{/if}
    </section>
  {:else}
    <section><h2>Melhores notas</h2>
      {#if vivo.estado.notas.length}
        <ol class="notas">{#each vivo.estado.notas as n, i (n.id)}
          <li><span class="num pos fraco">{i + 1}</span><span class="corta"><strong>{n.cantor}</strong><br /><span class="pequeno fraco">{n.titulo}</span></span><b class="num nota">{virgula(n.nota)}</b></li>
        {/each}</ol>
      {:else}<p class="fraco">Ninguém cantou ainda.</p>{/if}
    </section>
  {/if}
</div>

{#if !vivo.ligado && vivo.estado}<p class="caiu" role="status">Reconectando…</p>{/if}

<nav class="noite" bind:clientHeight={doca}>
  <div class="borda"><Grao paradas={[[0.38, null], [0.5, AZUL], [0.9, TINTA]]} ruido={0.11} /></div>
  {#if minhaVez || ofereceMic}
    <section class="vez">
      <Grao paradas={BRASA} ruido={0.09} curva={-0.25} />
      <div><h2>{minhaVez ? "É a sua vez" : "Você é a próxima pessoa"}</h2>
        <p class="corta">{(minhaVez ? cantando : minhas[0])?.dados?.titulo}</p></div>
      {#if ofereceMic}<MicCelular {vivo} {minhaVez} />{/if}
      {#if minhaVez && vivo.tocando}
        <div class="controle"><span>Tom</span>
          <button class="icone" aria-label="Baixar o tom" onclick={() => controle("tom", (vivo.tocando?.tom ?? 0) - 1)}><Minus /></button>
          <b class="num">{tomTexto(vivo.tocando.tom)}</b>
          <button class="icone" aria-label="Subir o tom" onclick={() => controle("tom", (vivo.tocando?.tom ?? 0) + 1)}><Plus /></button></div>
        {#if cantando?.dados?.separada}
          <label class="controle"><span>Voz original</span><input type="range" min="0" max="1" step="0.05" value={vivo.tocando.voz} onchange={(x) => controle("voz", +x.currentTarget.value)} /></label>
        {/if}
      {/if}
    </section>
  {:else if cantando?.dados || vezTexto}
    <button class="agora" onclick={() => (aba = "fila")}>
      {#if cantando?.dados}<img src={capa(cantando.dados)} alt="" />{/if}
      <span class="corta"><strong>{cantando ? `${cantando.cantor} está cantando` : vezTexto}</strong><br /><span class="pequeno fraco">{cantando ? vezTexto || cantando.dados?.titulo : faltam === 0 ? "Vá para perto do palco" : minhas[0]?.dados?.titulo ?? ""}</span></span>
      {#if cantando && vivo.tocando?.duracao}<i style:width="{(100 * vivo.tocando.tempo) / vivo.tocando.duracao}%"></i>{/if}
    </button>
  {/if}
  <div class="abas" style:--aba={ABAS.findIndex(([x]) => x === aba)}>
    {#each ABAS as [id, nome, Icone] (id)}
      <button aria-current={aba === id ? "page" : undefined} onclick={() => { aba = id; scrollTo(0, 0); }}>
        <Icone size={24} />{nome}{#if id === "minhas" && minhas.length}<b class="num">{minhas.length}</b>{/if}</button>
    {/each}
  </div>
</nav>

{#snippet marca(video: string)}
  {#if deOutros.has(video) && !meusVideos.has(video)}<span class="com pequeno fraco">Na fila com <b class="corta">{deOutros.get(video)}</b></span>{:else}
  <span class={["mais", { feito: naMinha(video) }]}><span class={{ fora: naMinha(video) }}><Plus size={24} /></span><span class={{ fora: !naMinha(video) }}><Check size={20} /></span>{#if naMinha(video)}<span class="so-leitor">Na sua fila</span>{/if}</span>{/if}
{/snippet}

{#if saindoDaqui}
  <Folha titulo="Sair do evento" fechar={() => (saindoDaqui = false)}>
    <p>Seus pedidos continuam na fila, mas você não poderá mais mexer neles.</p>
    <button class="botao perigo" onclick={deixar}>Sair do evento</button>
  </Folha>
{/if}

{#if trocando}
  <Folha titulo={trocando.dados?.titulo ?? trocando.titulo ?? "Música"} fechar={() => (trocando = null)}>
    <form onsubmit={(x) => { x.preventDefault(); trocarCantor(); }}>
      <label class="campo"><span>Quem vai cantar</span><input bind:value={cantor} maxlength="60" required /></label>
      <button class="botao forte" disabled={!cantor.trim() || cantor === trocando.cantor}>Salvar nome</button>
      <button type="button" class="botao perigo" onclick={() => tirar(trocando!)}>Tirar da fila</button>
    </form>
  </Folha>
{/if}

{#if escolha}
  <Folha titulo={m?.titulo ?? v?.titulo ?? "Música"} fechar={() => (escolha = null)}>
    <form onsubmit={(x) => { x.preventDefault(); pedir(); }}>
      <!-- svelte-ignore a11y_autofocus -->
      <label class="campo"><span>Quem vai cantar</span><input bind:value={cantor} maxlength="60" autofocus /></label>
      <button class="botao forte" disabled={enviando}>Colocar na fila</button>
    </form>
  </Folha>
{/if}

<style>
  .tela { max-width: 640px; margin: 0 auto; padding: calc(16px + env(safe-area-inset-top)) var(--margem) calc(var(--base, 64px) + 64px); display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; }
  header { display: flex; justify-content: space-between; align-items: center; gap: 12px; min-height: 48px; }
  header .botao { margin-right: -12px; }
  h1 { font-size: 1.625rem; padding-bottom: 2px; }
  section { display: grid; grid-template-columns: minmax(0, 1fr); gap: 4px; }
  section + section { margin-top: 16px; }
  section > .botao { justify-self: start; margin-top: 12px; }
  .titulo { display: flex; align-items: baseline; justify-content: space-between; }
  li :global(.linha > svg) { color: var(--fraco); flex: none; }
  .busca { position: sticky; top: calc(8px + env(safe-area-inset-top)); z-index: 5; display: flex; align-items: center; }
  .busca :global(svg) { position: absolute; left: 16px; color: var(--fraco); pointer-events: none; }
  .busca input { padding-left: 48px; border-radius: 99px; }
  form:not(.busca) { display: grid; gap: 16px; }
  .mais { display: grid; place-items: center; flex: none; width: 40px; height: 40px; border-radius: 99px; background: var(--mais); transition: background 0.2s; }
  .mais > span:not(.so-leitor) { grid-area: 1 / 1; display: grid; transition: opacity 0.2s, filter 0.2s; }
  .mais .fora { opacity: 0; filter: blur(4px); }
  .feito { background: var(--azul); color: #fff; }
  .com { flex: none; max-width: 88px; text-align: right; line-height: 1.25; }
  .com b { display: block; }
  .notas li { display: flex; gap: 12px; align-items: center; padding: 8px 0; }
  .notas .corta { flex: 1; }
  .pos { width: 24px; font-weight: 650; }
  .nota { font: 700 1.5rem var(--titulo); }
  .caiu { position: fixed; z-index: 11; inset: calc(8px + env(safe-area-inset-top)) auto auto 50%; translate: -50% 0; padding: 8px 16px; border-radius: 99px; background: #a3201a; color: #fff; font-weight: 600; }

  nav { position: fixed; inset: auto 0 0; z-index: 10; background: var(--tinta); padding-bottom: env(safe-area-inset-bottom); }
  .borda { position: absolute; inset: auto 0 100%; height: 48px; margin-bottom: -1px; pointer-events: none; }
  .vez, .agora { width: calc(100% - 2 * var(--margem)); max-width: calc(640px - 2 * var(--margem)); margin: 0 auto; }
  .vez { position: relative; overflow: hidden; isolation: isolate; gap: 12px; padding: 16px; border-radius: var(--r-g); background: var(--laranja); color: var(--tinta); animation: entra 0.3s var(--sai); }
  .vez > :global(canvas) { z-index: -1; }
  .vez h2 { font-size: 1.75rem; }
  .vez div > .corta { font-weight: 600; }
  .controle { display: grid; grid-template-columns: 1fr auto 80px auto; align-items: center; text-align: center; font-weight: 650; }
  .controle span { text-align: left; }
  label.controle { grid-template-columns: auto 1fr; gap: 16px; }
  .vez input { accent-color: var(--tinta); }
  .agora { position: relative; display: flex; align-items: center; gap: 12px; padding: 8px; border-radius: 16px; background: var(--mais); text-align: left; overflow: hidden; }
  .agora img { width: 44px; height: 44px; object-fit: cover; border-radius: var(--r-p); flex: none; }
  .agora > .corta { min-height: 44px; }
  .agora i { position: absolute; left: 0; bottom: 0; height: 4px; background: var(--laranja); transition: width 0.35s linear; }
  .abas { position: relative; display: flex; max-width: 640px; margin: 0 auto; }
  /* Um marcador só, que desliza até a aba escolhida. */
  .abas::before { content: ""; position: absolute; top: 8px; left: calc(12.5% - 28px); width: 56px; height: 32px; border-radius: 99px; background: var(--mais); translate: calc(var(--aba) * (min(100vw, 640px) / 4)) 0; transition: translate 0.28s var(--sai); }
  .abas button { position: relative; flex: 1; display: grid; justify-items: center; gap: 4px; padding: 12px 0 8px; font-size: 0.8125rem; font-weight: 650; }
  .abas b { position: absolute; top: 4px; left: calc(50% + 8px); min-width: 20px; padding: 0 4px; border-radius: 99px; background: var(--laranja); color: var(--tinta); font-size: 0.75rem; line-height: 20px; }
</style>
