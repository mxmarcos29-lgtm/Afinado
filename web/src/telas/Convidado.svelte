<script lang="ts">
  import Check from "@lucide/svelte/icons/check";
  import ListMusic from "@lucide/svelte/icons/list-music";
  import Minus from "@lucide/svelte/icons/minus";
  import Music from "@lucide/svelte/icons/music";
  import Plus from "@lucide/svelte/icons/plus";
  import Search from "@lucide/svelte/icons/search";
  import Trash from "@lucide/svelte/icons/trash-2";
  import Trophy from "@lucide/svelte/icons/trophy";
  import User from "@lucide/svelte/icons/user-round";
  import { onDestroy } from "svelte";
  import { SvelteSet } from "svelte/reactivity";
  import { api, capa, dia, ler, tempo, tomTexto, virgula, type Eu, type Musica, type Pedido, type Video } from "../lib/api";
  import { AZUL, BRASA, TINTA } from "../lib/cores";
  import { recados, rota } from "../lib/rota.svelte";
  import { Vivo } from "../lib/vivo.svelte";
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

  let aba = $state<"musicas" | "fila" | "minhas" | "notas">("musicas");
  let busca = $state("");
  let biblioteca = $state.raw<Musica[]>([]), videos = $state.raw<Video[]>([]);
  let buscando = $state(false), falhaBusca = $state(""), buscada = $state("");
  let vez = 0;

  async function filtrar(q: string) {
    const v = ++vez;
    try {
      const r = await ler<{ musicas: Musica[] }>(`/musicas?busca=${encodeURIComponent(q)}`);
      if (v === vez) biblioteca = r.musicas;
    } catch { /* a reconexão tenta de novo */ }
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

  const online = $derived(videos.filter((v) => !biblioteca.some((m) => m.video === v.video)));

  type Escolha = { musica?: Musica; video?: Video };
  let escolha = $state.raw<Escolha | null>(null);
  // svelte-ignore state_referenced_locally
  const meuNome = eu.papel === "admin" ? "" : (eu.nome ?? "");
  let cantor = $state(meuNome), enviando = $state(false);
  const v = $derived(escolha?.video), m = $derived(escolha?.musica);
  const meusVideos = $derived(new Set(minhas.map((p) => p.dados?.video ?? p.video)));
  const deOutros = $derived(new Map(fila.filter((p) => p.estado !== "cantando" && !minhas.includes(p)).map((p) => [p.dados?.video ?? p.video, p.cantor])));
  const indo = new SvelteSet<string>();
  let trocando = $state.raw<Pedido | null>(null);

  const mandar = (x: Escolha, quem: string) => api<{ id: number; pendente: boolean }>("POST", `/eventos/${evento}/pedidos`,
    { cantor: quem, ...(x.musica ? { musica: x.musica.id } : { video: x.video!.video, titulo: x.video!.titulo, canal: x.video!.canal }) });
  /** Um toque e está na fila. O anfitrião pede por outras pessoas, então ele escolhe o nome antes. */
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
  const tirar = (p: Pedido) => recados.tentar(() => api("DELETE", `/eventos/${evento}/pedidos/${p.id}`), "Música retirada.");
  const controle = (acao: string, valor: number) => recados.tentar(() => api("POST", `/eventos/${evento}/controle`, { acao, valor }));
  const deixar = async () => {
    if (eu.papel === "admin") { rota.ir(`/evento/${evento}`); return; }
    if (!confirm("Sair do evento neste aparelho? Seus pedidos continuam na fila, mas você não poderá mais mexer neles.")) return;
    if (await recados.tentar(() => api("POST", "/sair"))) { await sair(); rota.ir("/"); }
  };
  const ABAS = [["musicas", "Músicas", Music], ["fila", "Fila", ListMusic], ["minhas", "Minhas", User], ["notas", "Notas", Trophy]] as const;
</script>

{#if cantando?.dados}<div class="fundo" style:background-image="url({capa(cantando.dados)})"></div>{/if}

<div class="tela">
  <header>
    <div class="corta"><h1 class="corta">{e?.nome ?? "…"}</h1>{#if e?.data && e.estado === "aberto"}<p class="fraco pequeno">{dia(e.data)}</p>{/if}</div>
    <button class="botao limpo pequeno fraco" onclick={deixar}>{eu.papel === "admin" ? "Voltar" : "Sair"}</button>
  </header>

  {#if !vivo.ligado && vivo.estado}<p class="faixa" role="status">Reconectando…</p>{/if}
  {#if e?.estado === "encerrado"}<p class="faixa">Este evento terminou. Obrigado por cantar.</p>{/if}

  {#if minhaVez || ofereceMic}
    <section class="vez">
      <Grao paradas={BRASA} ruido={0.09} curva={-0.25} />
      <h2>{minhaVez ? "É a sua vez" : "Você é a próxima pessoa"}</h2>
      <p class="qual">{(minhaVez ? cantando : minhas[0])?.dados?.titulo}</p>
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
  {:else if faltam >= 0 && palcoAberto}
    <p class="faixa">{faltam === 0 ? "Você é a próxima pessoa. Vá para perto do palco." : faltam === 1 ? "Falta uma música para a sua vez." : `Faltam ${faltam} músicas para a sua vez.`}</p>
  {/if}

  {#if aba === "musicas"}
    <form class="busca" role="search" onsubmit={(x) => { x.preventDefault(); procurar(); (document.activeElement as HTMLElement)?.blur(); }}>
      <Search size={20} />
      <input type="search" bind:value={busca} placeholder="Música, artista ou link do YouTube" aria-label="Buscar música" enterkeyhint="search" autocomplete="off" />
    </form>
    {#if biblioteca.length}
      <section>
        <h2>{busca.trim() ? "Já preparadas" : "Prontas para cantar"}</h2>
        <ul>{#each biblioteca as m (m.id)}
          <LinhaMusica {m} clicar={() => tocar({ musica: m })}>
            {#snippet acoes()}{@render marca(m.video)}{/snippet}
          </LinhaMusica>
        {/each}</ul>
      </section>
    {/if}
    {#if buscando || online.length || falhaBusca || (buscada && !buscando)}
      <section>
        <h2>No YouTube</h2>
        {#if buscando}<p class="fraco">Buscando…</p>
        {:else if falhaBusca}<p class="fraco">{falhaBusca} <button class="botao limpo" onclick={() => procurar()}>Tentar de novo</button></p>
        {:else if !online.length}<p class="fraco">Nada novo com esse nome. Tente só o título ou só o artista.</p>{/if}
        <ul>{#each online as v (v.video)}
          <li><button class="video" onclick={() => tocar({ video: v })}>
            <img src={capa(v)} alt="" loading="lazy" />
            <span><strong>{v.titulo}</strong><span class="pequeno fraco corta">{v.canal}<span class="num dur">{tempo(v.duracao)}</span></span>
              {#if v.karaoke}<span class="pequeno aviso">Versão sem voz: fica sem nota</span>{/if}</span>
            {@render marca(v.video)}
          </button></li>
        {/each}</ul>
      </section>
    {:else if !busca && !biblioteca.length && vivo.estado}
      <p class="vazio">Busque a música que você quer cantar. Ela é preparada antes da festa.</p>
    {/if}
  {:else if aba === "fila"}
    {#if cantando}<section><h2>No palco</h2><ul><LinhaMusica m={cantando.dados} quem={cantando.cantor} /></ul></section>{/if}
    <section><h2>Próximas</h2>
      {#if espera.length}<ul>{#each espera as p, i (p.id)}<LinhaMusica m={p.dados} titulo={p.titulo ?? ""} quem={p.cantor} numero={i + 1} />{/each}</ul>
      {:else}<p class="fraco">A fila está vazia.</p>{/if}
    </section>
  {:else if aba === "minhas"}
    <section><h2>Minhas músicas</h2>
      {#if minhas.length}
        <ul>{#each minhas as p (p.id)}
          <LinhaMusica m={p.estado === "pendente" ? null : p.dados} titulo={p.titulo ?? p.dados?.titulo ?? ""} quem={p.cantor === eu.nome ? "" : p.cantor} mostrarPronta clicar={() => { trocando = p; cantor = p.cantor; }}>
            {#snippet acoes()}<button class="icone" aria-label="Tirar da fila" onclick={() => tirar(p)}><Trash size={20} /></button>{/snippet}
          </LinhaMusica>
        {/each}</ul>
        {#if e && eu.papel !== "admin"}<p class="fraco pequeno">{minhas.length} de {e.max_por_pessoa} músicas. Toque numa delas para trocar quem canta.</p>{/if}
      {:else}<p class="fraco">Você ainda não escolheu nenhuma música.</p><button class="botao forte" onclick={() => (aba = "musicas")}>Escolher músicas</button>{/if}
    </section>
  {:else}
    <section><h2>Melhores notas</h2>
      {#if vivo.estado?.notas.length}
        <ol class="notas">{#each vivo.estado.notas as n, i (n.id)}
          <li><b class="num pos">{i + 1}</b><span class="corta"><strong>{n.cantor}</strong><br /><span class="pequeno fraco">{n.titulo}</span></span><b class="num nota">{virgula(n.nota)}</b></li>
        {/each}</ol>
      {:else}<p class="fraco">As notas aparecem aqui conforme o pessoal canta.</p>{/if}
    </section>
  {/if}
</div>

<nav class="noite">
  <div class="borda"><Grao paradas={[[0.38, null], [0.5, AZUL], [0.9, TINTA]]} ruido={0.11} /></div>
  {#if cantando?.dados && !minhaVez}
    <button class="agora" onclick={() => (aba = "fila")}>
      <img src={capa(cantando.dados)} alt="" />
      <span class="corta"><strong>{cantando.cantor}</strong> está cantando<br /><span class="pequeno fraco">{cantando.dados.titulo}</span></span>
      {#if vivo.tocando?.duracao}<i style:width="{(100 * vivo.tocando.tempo) / vivo.tocando.duracao}%"></i>{/if}
    </button>
  {/if}
  <div class="abas">
    {#each ABAS as [id, nome, Icone] (id)}
      <button aria-current={aba === id ? "page" : undefined} onclick={() => { aba = id; scrollTo(0, 0); }}>
        <Icone size={22} />{nome}{#if id === "minhas" && minhas.length}<b class="num">{minhas.length}</b>{/if}</button>
    {/each}
  </div>
</nav>

{#snippet marca(video: string)}
  {#if deOutros.has(video) && !meusVideos.has(video)}<span class="com pequeno fraco">Na fila com <b class="corta">{deOutros.get(video)}</b></span>{:else}
  <span class={["mais", { feito: meusVideos.has(video) }]}>{#if meusVideos.has(video)}<Check size={20} /><span class="so-leitor">Na sua fila</span>{:else if indo.has(video)}<span class="gira"></span>{:else}<Plus size={22} />{/if}</span>{/if}
{/snippet}

{#if trocando}
  <Folha titulo="Quem vai cantar" fechar={() => (trocando = null)}>
    <form onsubmit={(x) => { x.preventDefault(); trocarCantor(); }}>
      <label class="campo"><span>{trocando.dados?.titulo ?? trocando.titulo}</span><input bind:value={cantor} maxlength="60" required /></label>
      <button class="botao forte" disabled={!cantor.trim()}>Salvar</button>
    </form>
  </Folha>
{/if}

{#if escolha}
  <Folha titulo="Cantar esta música" fechar={() => (escolha = null)}>
    <div class="escolhida"><img src={capa(m ?? v!)} alt="" /><p><strong>{m?.titulo ?? v?.titulo}</strong><br /><span class="fraco">{m?.artista ?? v?.canal}</span></p></div>
    <form onsubmit={(x) => { x.preventDefault(); pedir(); }}>
      <label class="campo"><span>Quem vai cantar</span><input bind:value={cantor} maxlength="60" placeholder={eu.nome} /></label>
      {#if v}<p class="fraco pequeno">A música vai ser baixada, a voz separada e a letra sincronizada. Isso leva alguns minutos.</p>{/if}
      <button class="botao forte" disabled={enviando}>Colocar na fila</button>
    </form>
  </Folha>
{/if}

<style>
  .fundo { position: fixed; inset: -40px; background-size: cover; background-position: center; opacity: 0.16; filter: blur(30px); mask: linear-gradient(#000, transparent 65%); pointer-events: none; }
  .tela { position: relative; max-width: 640px; margin: 0 auto; padding: calc(16px + env(safe-area-inset-top)) 20px calc(170px + env(safe-area-inset-bottom)); display: grid; grid-template-columns: minmax(0, 1fr); gap: 20px; }
  header { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
  header .botao { margin-right: -12px; }
  h1 { font-size: 1.625rem; padding-bottom: 2px; }
  section { display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px; }
  section + section { margin-top: 12px; }
  .busca { position: sticky; top: calc(8px + env(safe-area-inset-top)); z-index: 5; display: flex; align-items: center; }
  .busca :global(svg) { position: absolute; left: 16px; color: var(--fraco); pointer-events: none; }
  .busca input { padding-left: 46px; min-height: 52px; border-radius: 99px; }
  .faixa { padding: 12px 16px; border-radius: 14px; background: var(--mais); font-weight: 600; }
  .vez { position: relative; overflow: hidden; isolation: isolate; background: var(--laranja); color: var(--tinta); padding: 22px 20px 20px; gap: 14px; border-radius: 20px; animation: entra 0.4s var(--sai); }
  .vez h2 { font-size: 2.25rem; }
  .vez > :global(canvas) { z-index: -1; }
  .qual { font-weight: 650; margin-top: -8px; }
  .controle { display: grid; grid-template-columns: 1fr auto 84px auto; align-items: center; text-align: center; font-weight: 650; }
  .controle span { text-align: left; }
  label.controle { grid-template-columns: auto 1fr; gap: 16px; }
  .vez input { accent-color: var(--tinta); }
  .video { display: flex; gap: 14px; align-items: center; width: 100%; text-align: left; padding: 8px 0; }
  .video img { width: 112px; aspect-ratio: 16/9; object-fit: cover; border-radius: 10px; background: var(--mais); flex: none; }
  .video > span { display: grid; min-width: 0; gap: 2px; }
  .video strong { display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; line-height: 1.3; }
  .dur { margin-left: 8px; }
  .aviso { color: var(--destaque); }
  .video > span:nth-child(2) { flex: 1; }
  .mais { display: grid; place-items: center; flex: none; width: 40px; height: 40px; border-radius: 99px; background: var(--mais); }
  .video > .mais { display: grid; }
  .video > .com { flex: none; display: block; }
  .com { flex: none; max-width: 90px; text-align: right; line-height: 1.25; }
  .com b { display: block; }
  .feito { background: var(--azul); color: var(--creme); }
  .gira { width: 18px; height: 18px; border-radius: 50%; border: 2px solid; border-right-color: transparent; animation: gira 0.7s linear infinite; }
  @keyframes gira { to { rotate: 1turn; } }
  .vazio { padding: 48px 12px; text-align: center; color: var(--fraco); font-size: 1.125rem; }
  .notas li { display: flex; gap: 14px; align-items: center; padding: 10px 0; }
  .notas .corta { flex: 1; }
  .pos { width: 28px; color: var(--fraco); font: 700 1.25rem var(--titulo); }
  .notas li:first-child .pos, .notas li:first-child .nota { color: var(--destaque); }
  .nota { font: 700 1.5rem var(--titulo); }
  section > .botao { justify-self: start; }
  nav { position: fixed; inset: auto 0 0; z-index: 10; background: var(--tinta); padding-bottom: env(safe-area-inset-bottom); }
.borda { position: absolute; inset: auto 0 100%; height: 44px; margin-bottom: -1px; pointer-events: none; }
  .agora { position: relative; display: flex; align-items: center; gap: 12px; width: calc(100% - 24px); max-width: 616px; margin: 0 auto; padding: 8px; border-radius: 14px; background: var(--mais); text-align: left; overflow: hidden; }
  .agora img { width: 44px; height: 44px; object-fit: cover; border-radius: 8px; flex: none; }
  .agora i { position: absolute; left: 0; bottom: 0; height: 3px; background: var(--laranja); transition: width 1s linear; }
  .abas { display: flex; max-width: 640px; margin: 0 auto; }
  .abas button { position: relative; flex: 1; display: grid; justify-items: center; gap: 2px; padding: 10px 0 8px; font-size: 0.8125rem; font-weight: 650; color: var(--fraco); }
  .abas button[aria-current] { color: var(--creme); }
  .abas b { position: absolute; top: 4px; left: calc(50% + 8px); min-width: 18px; padding: 0 5px; border-radius: 9px; background: var(--laranja); color: var(--tinta); font-size: 0.75rem; line-height: 18px; }
  .escolhida { display: flex; gap: 16px; align-items: center; }
  .escolhida img { width: 120px; aspect-ratio: 16/9; object-fit: cover; border-radius: 10px; flex: none; }
  .escolhida p { min-width: 0; overflow-wrap: anywhere; }
  form { display: grid; gap: 16px; }
  form.busca { display: flex; }
</style>
