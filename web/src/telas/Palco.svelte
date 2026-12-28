<script lang="ts">
  import ArrowLeft from "@lucide/svelte/icons/arrow-left";
  import Maximize from "@lucide/svelte/icons/maximize";
  import Mic from "@lucide/svelte/icons/mic";
  import Minus from "@lucide/svelte/icons/minus";
  import Pause from "@lucide/svelte/icons/pause";
  import Play from "@lucide/svelte/icons/play";
  import Plus from "@lucide/svelte/icons/plus";
  import RotateCcw from "@lucide/svelte/icons/rotate-ccw";
  import SkipForward from "@lucide/svelte/icons/skip-forward";
  import { onDestroy } from "svelte";
  import { api, capa, dia, ler, tempo, tomTexto, virgula, type DadosPalco, type Pedido } from "../lib/api";
  import { Juiz, type Exigencia, type Juizo, type Resultado } from "../lib/nota";
  import { recados, rota } from "../lib/rota.svelte";
  import { Som } from "../lib/som";
  import { Vivo, type Comando } from "../lib/vivo.svelte";
  import Folha from "../partes/Folha.svelte";
  import Letra from "../partes/Letra.svelte";
  import Melodia from "../partes/Melodia.svelte";
  import Qr from "../partes/Qr.svelte";

  let { evento }: { evento: number } = $props();
  // svelte-ignore state_referenced_locally
  const vivo = new Vivo(evento, true, comandar);
  const estado = $derived(vivo.estado);
  $effect(() => { if (vivo.expulso) location.reload(); });

  // -- ajustes deste aparelho ----------------------------------------------------------------------
  interface Ajustes { mic: string; eco: boolean; retorno: number; voz: number; instrumental: number; sozinho: boolean; exigencia: Exigencia; video: boolean }
  const padrao: Ajustes = { mic: "", eco: false, retorno: 0, voz: 0.15, instrumental: 1, sozinho: true, exigencia: "normal", video: true };
  const aj = $state<Ajustes>({ ...padrao, ...JSON.parse(localStorage.getItem("cantoria-palco") ?? "{}") });
  $effect(() => localStorage.setItem("cantoria-palco", JSON.stringify(aj)));

  // svelte-ignore non_reactive_update
  let som: Som | null = null;
  let aberto = $state(false); // o navegador só libera som depois de um toque
  let mics = $state.raw<MediaDeviceInfo[]>([]), micOk = $state(false), nivel = $state(0), micErro = $state("");
  let ajustando = $state(false);

  type Fase = "espera" | "carregando" | "cantando" | "nota";
  let fase = $state<Fase>("espera");
  let pedido = $state.raw<Pedido | null>(null), dados = $state.raw<DadosPalco | null>(null);
  let juiz: Juiz | null = null;
  let tocando = $state(false), agora = $state(0), tom = $state(0), parcial = $state<number | null>(null);
  let juizo = $state.raw<{ texto: Juizo; n: number } | null>(null);
  let final = $state.raw<(Resultado & { posicao: number; recorde: { cantor: string; nota: number } | null }) | null>(null);
  let contador = $state(0);
  let letraEl = $state<Letra>(), melodiaEl = $state<Melodia>(), videoEl = $state<HTMLVideoElement>();
  let mexeu = $state(0), visivel = $state(true);
  let endereco = $state("");
  ler<{ endereco: string }>("/endereco").then((r) => (endereco = r.endereco || location.origin)).catch(() => (endereco = location.origin));

  const espera = $derived(estado?.fila.filter((p) => p.estado === "espera") ?? []);
  /** Primeira que dá para cantar. Uma ainda no PC cede a vez a outra já pronta. */
  const proximo = $derived(
    espera.find((p) => p.dados?.tocavel && (p.dados.separada || p.dados.estado === "pronta" || !estado?.pc)) ?? espera.find((p) => p.dados?.tocavel) ?? null,
  );
  const link = $derived(estado?.evento ? `${endereco}/e/${estado.evento.codigo}` : "");
  const temNota = $derived(!!dados?.notas.length && micOk);

  async function abrir() {
    som ??= new Som();
    som.aoTerminar = terminar;
    await som.ctx.resume();
    aberto = true;
    await ligarMic();
    document.documentElement.requestFullscreen?.().catch(() => {});
    void navigator.wakeLock?.request("screen").catch(() => {});
    armar();
  }
  async function ligarMic() {
    micErro = "";
    try {
      await som!.ligarMic(aj.mic, aj.eco);
      micOk = true;
      som!.retorno(aj.retorno);
    } catch (e) {
      micOk = false;
      const n = (e as Error).name;
      micErro = n === "NotAllowedError" ? "O navegador bloqueou o microfone. Libere nas permissões do site para ter nota."
        : n === "NotFoundError" ? "Nenhum microfone encontrado. Dá para cantar, mas sem nota."
        : n === "OverconstrainedError" ? "O microfone escolhido foi desligado. Escolha outro." : (e as Error).message;
    }
    mics = (await navigator.mediaDevices?.enumerateDevices().catch(() => []) ?? []).filter((d) => d.kind === "audioinput" && d.deviceId);
  }

  // -- a vez de cada um ----------------------------------------------------------------------------
  let relogio = 0;
  function armar() {
    clearInterval(relogio);
    contador = 0;
    if (!aberto || !aj.sozinho || !proximo) return;
    contador = 15;
    relogio = window.setInterval(() => {
      if (ajustando) return;
      if (!proximo || (fase !== "espera" && fase !== "nota")) { clearInterval(relogio); contador = 0; return; }
      if (--contador <= 0) { clearInterval(relogio); comecar(proximo); }
    }, 1000);
  }
  // alguém pediu a primeira música com o palco parado
  $effect(() => { if (proximo && fase === "espera" && aberto && !contador && aj.sozinho) armar(); });

  async function comecar(p: Pedido | null) {
    if (!p?.dados || !som || fase === "carregando" || fase === "cantando") return;
    clearInterval(relogio);
    contador = 0;
    fase = "carregando";
    pedido = p;
    final = null;
    try {
      await api("POST", `/eventos/${evento}/palco`, { acao: "chamar", pedido: p.id });
      dados = await ler<DadosPalco>(`/musicas/${p.dados.id}/palco`);
      await som.carregar(dados);
      tom = 0;
      await som.mudarTom(0);
      som.volumes(aj.voz, aj.instrumental);
      juiz = new Juiz(dados.notas, dados.letra?.linhas ?? [], aj.exigencia);
      parcial = null;
      juizo = null;
      agora = 0;
      fase = "cantando";
      await som.tocar();
      tocando = true;
      contar();
    } catch (e) {
      recados.dizer((e as Error).message, true);
      await api("POST", `/eventos/${evento}/palco`, { acao: "pular", pedido: p.id }).catch(() => {});
      sair();
    }
  }
  function sair() {
    som?.parar();
    tocando = false;
    fase = "espera";
    dados = null;
    pedido = null;
    juiz = null;
    armar();
  }
  async function pular() {
    if (fase === "nota") { const p = proximo; fase = "espera"; dados = null; if (p) comecar(p); else sair(); return; }
    if (fase !== "cantando" || !pedido) { comecar(proximo); return; }
    // Quem já cantou mais da metade leva a nota; antes disso é só pular.
    if (temNota && agora > (som?.duracao ?? 0) / 2) return terminar();
    await recados.tentar(() => api("POST", `/eventos/${evento}/palco`, { acao: "pular", pedido: pedido!.id }));
    sair();
  }
  async function terminar() {
    if (fase !== "cantando" || !pedido) return;
    som!.parar();
    tocando = false;
    const p = pedido, r = juiz?.resultado();
    if (r && temNota && r.presenca > 5) {
      final = { ...r, posicao: 0, recorde: null };
      fase = "nota";
      await recados.tentar(async () => {
        const x = await api<{ posicao: number; recorde_anterior: { cantor: string; nota: number } | null }>("POST", `/eventos/${evento}/notas`,
          { pedido: p.id, nota: r.nota, detalhes: { afinacao: r.afinacao, presenca: r.presenca, ritmo: r.ritmo, atraso: juiz?.atraso } });
        final = { ...r, posicao: x.posicao, recorde: x.recorde_anterior };
      });
    }
    await recados.tentar(() => api("POST", `/eventos/${evento}/palco`, { acao: "terminou", pedido: p.id }));
    if (fase === "nota") armar(); else sair();
  }

  // -- comandos ------------------------------------------------------------------------------------
  function comandar(c: Comando) {
    const v = c.valor ?? 0;
    if (c.acao === "pular") pular();
    else if (c.acao === "voz") volume("voz", v);
    else if (c.acao === "instrumental") volume("instrumental", v);
    else if (c.acao === "tom") mudarTom(v);
    else if (c.acao === "tocar") { if (fase === "cantando") { if (!tocando) alternar(); } else comecar(proximo); }
    else if (c.acao === "pausar" && tocando) alternar();
    else if (c.acao === "reiniciar") irPara(0);
    else if (c.acao === "ir") irPara(v);
  }
  async function alternar() {
    if (fase !== "cantando") return comecar(proximo);
    if (tocando) som!.pausar(); else await som!.tocar();
    tocando = som!.tocando;
    contar();
  }
  function volume(qual: "voz" | "instrumental", v: number) {
    aj[qual] = Math.min(1, Math.max(0, v));
    som?.volumes(aj.voz, aj.instrumental);
    contar();
  }
  async function mudarTom(n: number) {
    if (fase !== "cantando") return;
    tom = Math.min(6, Math.max(-6, Math.round(n)));
    await som!.mudarTom(tom);
    if (juiz) juiz.tom = tom;
    contar();
  }
  async function irPara(t: number) {
    if (fase !== "cantando") return;
    await som!.ir(t);
    juiz?.voltar(t);
    melodiaEl?.limpar();
    if (t < 1) parcial = null;
  }
  const contar = () => vivo.contar(fase === "cantando"
    ? { pedido: pedido?.id ?? null, tempo: agora, duracao: som?.duracao ?? 0, tocando, voz: aj.voz, instrumental: aj.instrumental, tom } : { pedido: null, tocando: false });

  // -- a cada quadro -------------------------------------------------------------------------------
  let quadro = 0, ultimo = 0, segundo = 0;
  function rodar(ms: number) {
    quadro = requestAnimationFrame(rodar);
    if (!som) return;
    const dt = Math.min(0.1, (ms - ultimo) / 1000);
    ultimo = ms;
    const voz = micOk ? som.ouvirMic() : NaN;
    if (ajustando || !dados) nivel = Math.max(som.nivelMic * 6, nivel * 0.85);
    if (fase !== "cantando" || !dados) return;
    const t = som.tempo;
    letraEl?.passo(t - dados.musica.atraso);
    if (juiz?.temMelodia) {
      const tm = t - dados.musica.atraso;
      if (tocando && micOk) juiz.ouvir(tm, dt, voz);
      const tv = tm - juiz.atraso, n = juiz.notaEm(tv);
      melodiaEl?.passo(tm, tv, tocando ? voz - tom : NaN, n, n ? juiz.valor(((voz - tom - n[2] + 18) % 12 + 12) % 12 - 6) : 0);
      const v = tocando && micOk ? juiz.verso(tm) : null;
      if (v) { juizo = { texto: v.juizo, n: (juizo?.n ?? 0) + 1 }; parcial = juiz.resultado().nota; }
    }
    if (videoEl && videoEl.readyState > 1) {
      const d = videoEl.currentTime - t;
      if (tocando && t < videoEl.duration - 0.3) {
        if (videoEl.paused) videoEl.play().catch(() => {});
        if (Math.abs(d) > 0.6) videoEl.currentTime = t;
        else videoEl.playbackRate = Math.abs(d) > 0.06 ? (d > 0 ? 0.95 : 1.05) : 1;
      } else if (!videoEl.paused) videoEl.pause();
    }
    if (ms - segundo > 250) {
      agora = t;
      if (Math.floor(ms / 1000) !== Math.floor(segundo / 1000)) contar();
      segundo = ms;
    }
  }
  quadro = requestAnimationFrame(rodar);
  onDestroy(() => { cancelAnimationFrame(quadro); clearInterval(relogio); vivo.fechar(); som?.fechar(); });

  $effect(() => {
    void mexeu;
    visivel = true;
    const t = setTimeout(() => (visivel = false), 3000);
    return () => clearTimeout(t);
  });
  function tecla(e: KeyboardEvent) {
    if (!aberto || ajustando || (e.target as HTMLElement).closest("input, select, textarea")) return;
    const k = e.key.toLowerCase();
    const f: Record<string, () => void> = {
      " ": alternar, enter: () => (fase === "cantando" ? undefined : pular()), n: pular, arrowleft: () => irPara(som!.tempo - 5), arrowright: () => irPara(som!.tempo + 5),
      arrowup: () => mudarTom(tom + 1), arrowdown: () => mudarTom(tom - 1), v: () => volume("voz", aj.voz > 0 ? 0 : 1), i: () => volume("instrumental", aj.instrumental > 0 ? 0 : 1),
      f: () => (document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen()),
    };
    if (f[k] && !(e.target instanceof HTMLButtonElement && (k === " " || k === "enter"))) { e.preventDefault(); f[k](); mexeu++; }
  }
  const FRASES: [number, string][] = [[95, "Impecável"], [85, "Voz de palco"], [70, "Mandou bem"], [50, "No caminho"], [0, "Valeu a coragem"]];
</script>

<svelte:window onkeydown={tecla} onpointermove={() => { if (!visivel || Math.random() < 0.05) mexeu++; }} />

<main class={{ "sem-cursor": fase === "cantando" && !visivel }}>
  {#if dados}
    <div class="fundo">
      {#if dados.video && aj.video}<video bind:this={videoEl} src="/midia/{dados.musica.id}/{dados.video}" muted playsinline preload="auto"></video>
      {:else}<img src={capa(dados.musica)} alt="" />{/if}
    </div>
  {:else if proximo?.dados}<div class="fundo parado"><img src={capa(proximo.dados)} alt="" /></div>{/if}

  {#if !aberto}
    <section class="abrir">
      <h1>{estado?.evento?.nome ?? "…"}</h1>
      <p class="fraco">Deixe esta tela na TV. Conecte o microfone antes de abrir para ter nota.</p>
      <button class="botao forte grande" onclick={abrir}><Mic /> Abrir o palco</button>
      <button class="botao limpo" onclick={() => rota.ir(`/evento/${evento}`)}><ArrowLeft size={20} /> Voltar</button>
    </section>
  {:else if fase === "cantando" && dados}
    <header>
      <div class="corta"><h2 class="corta">{dados.musica.titulo}</h2><p class="corta">{dados.musica.artista}</p></div>
      <div class="cantor"><p class="corta">{pedido?.cantor}</p>{#if temNota}<b class="num">{parcial === null ? "–" : virgula(parcial)}</b>{/if}</div>
    </header>
    <div class="melodia">{#if dados.notas.length}<Melodia bind:this={melodiaEl} notas={dados.notas} />{/if}
      {#if juizo}{#key juizo.n}<p class="juizo {juizo.texto === 'Perfeito' ? 'p' : juizo.texto === 'Ótimo' ? 'o' : ''}">{juizo.texto}</p>{/key}{/if}</div>
    <div class="versos">{#if dados.letra}<Letra bind:this={letraEl} letra={dados.letra} />{:else}<p class="fraco semletra">Esta música está sem letra.</p>{/if}</div>
  {:else if fase === "nota" && final}
    <section class="final">
      <div>
        <p class="quem">{pedido?.cantor}</p>
        <p class="valor num">{virgula(final.nota)}</p>
        <h2>{FRASES.find(([m]) => final!.nota >= m)![1]}</h2>
        <p class="fraco">{dados?.musica.titulo}{#if final.posicao}{" · "}{final.posicao}º lugar da noite{/if}</p>
        {#if final.recorde && final.nota > final.recorde.nota}<p>Novo recorde da música. O anterior era {virgula(final.recorde.nota)}, de {final.recorde.cantor}.</p>{/if}
      </div>
      <dl>{#each [["Afinação", final.afinacao], ["Presença", final.presenca], ["Ritmo", final.ritmo]] as const as [n, v] (n)}
        <div><dt>{n}</dt><dd class="num">{Math.round(v)}</dd><i style:--v="{v}%"></i></div>{/each}</dl>
    </section>
    {@render rodape()}
  {:else}
    <section class="saguao">
      <div class="convite">
        <h1>{estado?.evento?.nome}</h1>
        {#if link}<div class="qr"><Qr texto={link} /></div>
          <p>Aponte a câmera e peça sua música</p><p class="fraco">ou entre em <b>{endereco.replace(/^https?:\/\//, "")}</b> com o código <b class="codigo">{estado?.evento?.codigo}</b></p>{/if}
      </div>
      <div class="lista">
        {#if espera.length}
          <h2>Próximas</h2>
          <ol>{#each espera.slice(0, 6) as p, i (p.id)}
            <li style:--i={i} class={{ primeira: p.id === proximo?.id }}><span class="capa">{#if p.dados}<img src={capa(p.dados)} alt="" />{/if}</span>
              <span class="corta"><strong>{p.cantor}</strong><br /><span class="fraco">{p.dados?.titulo ?? p.titulo}{#if p.dados && !p.dados.tocavel}, preparando{/if}</span></span></li>
          {/each}</ol>
          {#if espera.length > 6}<p class="fraco">e mais {espera.length - 6}</p>{/if}
        {:else}<h2>A fila está vazia</h2><p class="fraco">{dia(estado?.evento?.data ?? null) && estado?.evento?.estado === "aberto" ? `A festa é ${dia(estado.evento.data)}.` : "Quem começa?"}</p>{/if}
      </div>
    </section>
    {@render rodape()}
  {/if}

  {#if aberto}
    <div class={["barra", { some: fase === "cantando" && !visivel }]}>
      {#if fase === "cantando"}
        <div class="tempo num"><span>{tempo(agora)}</span><input type="range" aria-label="Posição na música" min="0" max={som?.duracao ?? 1} step="0.1" value={agora} oninput={(e) => irPara(+e.currentTarget.value)} /><span>{tempo(som?.duracao ?? 0)}</span></div>
      {/if}
      <div class="botoes">
        {#if fase === "cantando"}
          <button class="icone cheio" onclick={alternar} aria-label={tocando ? "Pausar" : "Tocar"}>{#if tocando}<Pause fill="currentColor" />{:else}<Play fill="currentColor" />{/if}</button>
          <button class="icone" onclick={() => irPara(0)} aria-label="Recomeçar a música"><RotateCcw /></button>
          <button class="icone" onclick={pular} aria-label="Encerrar e ir para a próxima"><SkipForward /></button>
          <span class="grupo"><button class="icone" onclick={() => mudarTom(tom - 1)} aria-label="Baixar o tom"><Minus /></button><span class="num">Tom: {tomTexto(tom)}</span><button class="icone" onclick={() => mudarTom(tom + 1)} aria-label="Subir o tom"><Plus /></button></span>
          {#if dados?.musica.separada}
            <label class="faixa">Voz<input type="range" min="0" max="1" step="0.05" value={aj.voz} oninput={(e) => volume("voz", +e.currentTarget.value)} /></label>
            <label class="faixa">Instrumental<input type="range" min="0" max="1" step="0.05" value={aj.instrumental} oninput={(e) => volume("instrumental", +e.currentTarget.value)} /></label>
          {:else}<span class="fraco">Áudio original: a voz ainda não foi separada</span>{/if}
        {/if}
        <span class="fim"><button class="icone" onclick={() => (ajustando = true)} aria-label="Microfone e ajustes do palco"><Mic color={micOk ? "currentColor" : "var(--erro)"} /></button>
          <button class="icone" onclick={() => (document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen())} aria-label="Tela cheia"><Maximize /></button>
          <button class="icone" onclick={() => rota.ir(`/evento/${evento}`)} aria-label="Sair do palco"><ArrowLeft /></button></span>
      </div>
    </div>
  {/if}
  {#if aberto && !vivo.ligado}<p class="caiu" role="status">Sem contato com o NAS. Reconectando…</p>{/if}
</main>

{#snippet rodape()}
  <div class="rodape">
    {#if proximo?.dados}
      <div class="corta"><p class="corta chamada">{contador ? `Em ${contador} s, ` : "Agora é a vez de "}{proximo.cantor}</p><p class="fraco corta">{proximo.dados.titulo}{proximo.dados.artista ? `, ${proximo.dados.artista}` : ""}</p></div>
      <button class="botao forte grande" onclick={pular}><Play fill="currentColor" size={20} /> Cantar agora</button>
      {#if contador}<button class="botao grande" onclick={() => { clearInterval(relogio); contador = 0; aj.sozinho = false; }}>Esperar</button>{/if}
    {:else if espera.length}<p class="fraco">A próxima música ainda está sendo preparada.</p>{/if}
  </div>
{/snippet}

{#if ajustando}
  <Folha titulo="Ajustes do palco" fechar={() => (ajustando = false)}>
    <label class="campo"><span>Microfone</span>
      <select bind:value={aj.mic} onchange={ligarMic}><option value="">Padrão do computador</option>{#each mics as m, i (m.deviceId)}<option value={m.deviceId}>{m.label || `Microfone ${i + 1}`}</option>{/each}</select></label>
    {#if micErro}<p style:color="var(--erro)">{micErro} <button class="botao limpo" onclick={ligarMic}>Tentar de novo</button></p>
    {:else}<div><p class="pequeno fraco">Cante para testar</p><div class="nivel"><i style:width="{Math.min(100, nivel * 100)}%"></i></div></div>{/if}
    <label class="campo"><span>Volume do microfone nas caixas do computador</span><input type="range" min="0" max="1.5" step="0.05" bind:value={aj.retorno} oninput={() => som?.retorno(aj.retorno)} />
      <small class="fraco">Deixe em zero se o microfone já sai numa mesa ou caixa de som. Longe das caixas, para não dar microfonia.</small></label>
    <div>
      <label class="marcar"><input type="checkbox" bind:checked={aj.eco} onchange={ligarMic} /><span>Cancelar a música que entra no microfone<small>Use se a nota subir sem ninguém cantar.</small></span></label>
      <label class="marcar"><input type="checkbox" bind:checked={aj.sozinho} onchange={armar} /><span>Começar a próxima sozinho<small>Espera 15 segundos entre uma música e outra.</small></span></label>
      <label class="marcar"><input type="checkbox" bind:checked={aj.video} /><span>Mostrar o vídeo no fundo</span></label>
    </div>
    <label class="campo"><span>Exigência da nota (vale a partir da próxima música)</span><select bind:value={aj.exigencia}><option value="leve">Leve</option><option value="normal">Normal</option><option value="dura">Dura</option></select></label>
  </Folha>
{/if}

<style>
  main { position: fixed; inset: 0; overflow: hidden; background: var(--fundo); display: grid; grid-template: 100% / minmax(0, 1fr); font-size: clamp(1rem, 1.5vw, 3.5rem); }
  .sem-cursor { cursor: none; }
  main > :global(*) { grid-area: 1 / 1; }
  .fundo { position: absolute; inset: 0; animation: surge 0.8s; }
  .fundo::after { content: ""; position: absolute; inset: 0; background: linear-gradient(#000a, #0005 30%, #0007 55%, #000d); }
  .fundo video, .fundo img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .fundo img { filter: blur(6px); scale: 1.04; }
  .parado { opacity: 0.45; }
  @keyframes surge { from { opacity: 0; } }
  section, header, .melodia, .versos, .rodape, .barra { position: relative; }
  .grande { min-height: 3.4em; padding: 0 1.8em; font-size: 1em; }

  .abrir { align-self: center; padding: 6vw; display: grid; justify-items: start; gap: 24px; max-width: 900px; }
  .abrir h1 { font-size: clamp(2.5rem, 7vw, 6rem); }

  header { align-self: start; display: flex; justify-content: space-between; gap: 5vw; padding: 3.5vh 4vw; text-shadow: 0 1px 8px #000a; }
  header h2 { font-size: 1.7em; padding-bottom: 0.1em; }
  .cantor { text-align: right; flex: none; max-width: 40%; font-weight: 650; }
  .cantor b { display: block; font: 800 2.9em/1 var(--titulo); }
  .melodia { align-self: start; margin-top: 17vh; height: 31vh; padding: 0 2vw; }
  .juizo { position: absolute; left: 28%; top: 100%; translate: -50% 0; font: 800 2em var(--titulo); color: #fff; animation: juizo 1.4s var(--sai) both; text-shadow: 0 2px 10px #000a; }
  .juizo.p { color: var(--manga); }
  .juizo.o { color: var(--verde); }
  @keyframes juizo { 0% { opacity: 0; scale: 0.7; } 15%, 65% { opacity: 1; scale: 1; } 100% { opacity: 0; translate: -50% -30%; } }
  .versos { align-self: end; padding: 0 5vw 15vh; }
  .semletra { text-align: center; }

  .saguao { display: grid; grid-template-columns: minmax(0, 5fr) minmax(0, 6fr); gap: 6vw; padding: 7vh 5vw 20vh; align-items: center; height: 100%; }
  .saguao h1 { font-size: clamp(2.25rem, 4.6vw, 8rem); margin-bottom: 3vh; }
  .qr { width: min(38vh, 100%); margin-bottom: 2vh; }
  .codigo { font-family: var(--titulo); letter-spacing: 0.1em; color: var(--manga); }
  .lista h2 { font-size: 1.5em; margin-bottom: 0.8em; }
  .lista li { display: flex; align-items: center; gap: 1.1em; margin-left: calc(var(--i) * 0.9em); padding: 0.45em 0; animation: entra 0.5s var(--sai) calc(var(--i) * 50ms) backwards; }
  .lista strong { font-size: 1.2em; }
  .lista .corta { line-height: 1.35; }
  .primeira strong { color: var(--manga); }
  .capa { width: 6.4em; height: 3.9em; flex: none; background: var(--mais); clip-path: polygon(16% 0, 100% 0, 84% 100%, 0 100%); }
  .capa img { width: 100%; height: 100%; object-fit: cover; display: block; }

  .rodape { align-self: end; display: flex; align-items: center; gap: 1em; padding: 0 5vw 9.5vh; }
  .chamada { font: 800 1.7em var(--titulo); }
  .rodape .corta:first-child { flex: 1; }

  .final { display: grid; grid-template-columns: 3fr 2fr; gap: 6vw; align-items: center; padding: 5vh 6vw 22vh; height: 100%; }
  .quem { font: 800 2em var(--titulo); }
  .valor { font: 800 clamp(6rem, 17vw, 30rem)/0.95 var(--titulo); letter-spacing: -0.05em; color: var(--manga); animation: cresce 0.9s var(--sai); }
  .final h2 { font-size: 2.2em; margin: 0.2em 0; }
  @keyframes cresce { from { opacity: 0; scale: 0.8; } }
  dl { display: grid; gap: 1.4em; }
  dl div { display: grid; grid-template-columns: 1fr auto; font-size: 1.2em; font-weight: 650; }
  dd { font: 800 1.2em var(--titulo); }
  dl i { grid-column: 1 / -1; height: 6px; border-radius: 3px; background: linear-gradient(90deg, #fff var(--v), #fff3 var(--v)); }

  .barra { align-self: end; justify-self: center; width: min(1200px, 94vw); margin-bottom: 2vh; transition: opacity 0.3s, translate 0.3s var(--sai); font-size: 1rem; }
  .barra:not(:has(.tempo)) { width: 90vw; }
  .barra:has(.tempo) { background: #0b0c0ed9; backdrop-filter: blur(16px); border-radius: 24px; padding: 8px 16px; }
  .some { opacity: 0; translate: 0 20px; pointer-events: none; }
  .some:focus-within { opacity: 1; translate: 0; pointer-events: auto; }
  .tempo { display: flex; gap: 12px; align-items: center; }
  .botoes { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .cheio { background: #fff; color: #0b0c0e; }
  .grupo { display: flex; align-items: center; }
  .grupo .num { min-width: 7.5em; text-align: center; font-weight: 650; }
  .faixa { display: flex; align-items: center; gap: 8px; font-weight: 650; margin-left: 8px; }
  .faixa input { width: 110px; }
  .fim { margin-left: auto; display: flex; }
  .nivel { height: 10px; margin-top: 8px; border-radius: 5px; background: var(--mais); overflow: hidden; }
  .nivel i { display: block; height: 100%; background: var(--verde); }
  .caiu { position: absolute; top: 2vh; justify-self: center; background: #5b1a12; padding: 8px 18px; border-radius: 99px; }
  @media (max-width: 800px) {
    .saguao, .final { grid-template-columns: minmax(0, 1fr); align-content: center; overflow-y: auto; gap: 24px; }
    .rodape { flex-wrap: wrap; }
  }
</style>
