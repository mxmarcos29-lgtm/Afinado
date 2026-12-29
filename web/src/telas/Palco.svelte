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
  import { api, capa, dia, ler, tempo, tomTexto, type DadosPalco, type Pedido } from "../lib/api";
  import { FAIXAS, TINTA, type Parada } from "../lib/cores";
  import { guarda } from "../lib/guarda.svelte";
  import { distancia, Juiz, premiar, RelogioDoCelular, type Exigencia, type Juizo, type Resultado } from "../lib/nota";
  import { recados, rota } from "../lib/rota.svelte";
  import { Som } from "../lib/som";
  import { suspense, type Suspense } from "../lib/suspense";
  import { Vivo, type Canto, type Comando } from "../lib/vivo.svelte";
  import Confirmar from "../partes/Confirmar.svelte";
  import Folha from "../partes/Folha.svelte";
  import Pontos from "../partes/Pontos.svelte";
  import Letra from "../partes/Letra.svelte";
  import Melodia from "../partes/Melodia.svelte";
  import Qr from "../partes/Qr.svelte";

  let { evento }: { evento: number } = $props();
  // svelte-ignore state_referenced_locally
  const vivo = new Vivo(evento, true, comandar, ouvirCelular);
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
  const FITA: Parada[] = [[0, null], ...FAIXAS.slice(1)]; // sem fundo, para o vídeo aparecer atrás
  let abertura = $state<HTMLElement>();

  type Fase = "espera" | "carregando" | "cantando" | "nota";
  let fase = $state<Fase>("espera");
  let pedido = $state.raw<Pedido | null>(null), dados = $state.raw<DadosPalco | null>(null);
  let juiz: Juiz | null = null;
  let tocando = $state(false), agora = $state(0), tom = $state(0);
  let juizo = $state.raw<{ texto: Juizo; n: number } | null>(null);
  let final = $state.raw<(Resultado & { posicao: number; recorde: { cantor: string; nota: number } | null }) | null>(null);
  // A nota sobe e desce antes de parar. Só depois aparecem a colocação e a próxima pessoa.
  let mostrada = $state(0), revelada = $state(false);
  let show: { caminho: Suspense; ini: number } | null = null;
  let revelar = () => {};
  let contador = $state(0);
  let letraEl = $state<Letra>(), melodiaEl = $state<Melodia>(), videoEl = $state<HTMLVideoElement>();
  let sobe = $state(0); // verso de duas linhas: a tinta sobe junto
  let mexeu = $state(0), visivel = $state(true);
  let endereco = $state(""), publico = $state("");
  const liberaMic = !!navigator.mediaDevices; // só em https ou no próprio computador
  ler<{ endereco: string; publico: string }>("/endereco").then((r) => { endereco = r.endereco || location.origin; publico = r.publico; }).catch(() => (endereco = location.origin));

  const espera = $derived(estado?.fila.filter((p) => p.estado === "espera") ?? []);
  /** Primeira que dá para cantar. Uma ainda no PC cede a vez a outra já pronta. */
  const proximo = $derived(
    espera.find((p) => p.dados?.tocavel && (p.dados.separada || p.dados.estado === "pronta" || !estado?.pc)) ?? espera.find((p) => p.dados?.tocavel) ?? null,
  );
  // -- músicas guardadas neste computador: a festa longe do NAS não depende da internet na hora -----
  const daFila = $derived([...new Map((estado?.fila ?? []).flatMap((p) => (p.dados?.tocavel && p.dados.estado === "pronta" ? [[p.dados.id, p.dados] as const] : []))).values()]);
  const faltam = $derived(daFila.filter((m) => !guarda.tem(m)).length);
  const quantas = (n: number) => (n === 1 ? "1 música" : `${n} músicas`);
  let fundo = $state("");
  $effect(() => { const f = fundo; return () => { if (f.startsWith("blob:")) URL.revokeObjectURL(f); }; });
  const seguinte = $derived(proximo?.dados && fase === "cantando" && tocando ? `${proximo.dados.id}/${proximo.dados.versao}` : "");
  $effect(() => {
    if (!seguinte) return;
    const t = setTimeout(() => { if (proximo?.dados) void guarda.adiantar(proximo.dados, dados?.musica); }, 15_000); // a de agora chega primeiro
    return () => clearTimeout(t);
  });
  const link = $derived(estado?.evento ? `${endereco}/e/${estado.evento.codigo}` : "");
  /** Sem microfone neste computador, quem canta pode usar o próprio celular. */
  const peloCelular = $derived(aj.mic === "celular" || !micOk);
  let celularOuvido = $state(false);
  const temNota = $derived(!!dados?.notas.length && (peloCelular ? celularOuvido : true));
  $effect(() => { if (aberto && vivo.ligado) { void peloCelular; contar(); } });

  async function abrir() {
    som ??= new Som();
    som.aoTerminar = terminar;
    document.documentElement.requestFullscreen?.().catch(() => {});
    await som.ctx.resume();
    // Página recarregada no meio de uma música: quem estava cantando volta para o começo da fila.
    // Só abre depois que a fila chega corrigida, senão o botão ainda chamaria a pessoa seguinte.
    const parou = estado?.fila.find((p) => p.estado === "cantando")?.id;
    if (parou) {
      await api("POST", `/eventos/${evento}/palco`, { acao: "devolver", pedido: parou }).catch(() => {});
      for (let i = 0; i < 30 && estado?.fila.some((p) => p.id === parou && p.estado === "cantando"); i++) await new Promise((r) => setTimeout(r, 100));
    }
    aberto = true;
    await ligarMic();
    void navigator.wakeLock?.request("screen").catch(() => {});
    armar();
  }
  async function ligarMic() {
    micErro = "";
    if (aj.mic === "celular") {
      som!.desligarMic();
      micOk = false;
      return;
    }
    try {
      await som!.ligarMic(aj.mic, aj.eco);
      micOk = true;
      som!.retorno(aj.retorno);
    } catch (e) {
      micOk = false;
      const n = (e as Error).name;
      micErro = n === "NotAllowedError" ? "O navegador bloqueou o microfone. Libere nas permissões do site para ter nota."
        : n === "NotFoundError" ? "Nenhum microfone encontrado neste computador. Quem canta pode usar o próprio celular para ter nota."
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
      [fundo] = await Promise.all([dados.video ? guarda.video(dados.musica, dados.video) : "", som.carregar(dados)]);
      tom = 0;
      await som.mudarTom(0);
      som.volumes(aj.voz, aj.instrumental);
      juiz = new Juiz(dados.notas, dados.letra?.linhas ?? [], aj.exigencia, peloCelular ? 0.5 : 0.3);
      celularOuvido = false;
      doCelular = [];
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
  function fazerSuspense(nota: number): Promise<void> {
    const caminho = suspense(nota), parada = matchMedia("(prefers-reduced-motion: reduce)").matches;
    mostrada = 0;
    revelada = false;
    show = { caminho, ini: performance.now() };
    return new Promise((pronto) => {
      const t = setTimeout(() => revelar(), parada ? 0 : caminho.ms);
      revelar = () => { clearTimeout(t); show = null; mostrada = nota; revelada = true; pronto(); };
    });
  }
  async function pular() {
    if (fase === "nota" && !revelada) return revelar(); // com pressa: mostra logo a nota, sem passar para a próxima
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
    const p = pedido, cantou = juiz?.resultado();
    if (cantou && temNota && cantou.presenca > 5) {
      const r = { ...cantou, nota: premiar(cantou.nota) };
      final = { ...r, posicao: 0, recorde: null };
      const acabou = fazerSuspense(r.nota);
      fase = "nota";
      await recados.tentar(async () => {
        const x = await api<{ posicao: number; recorde_anterior: { cantor: string; nota: number } | null }>("POST", `/eventos/${evento}/notas`,
          { pedido: p.id, nota: r.nota, detalhes: { afinacao: r.afinacao, presenca: r.presenca, ritmo: r.ritmo, cantada: cantou.nota, atraso: juiz?.atraso } });
        final = { ...r, posicao: x.posicao, recorde: x.recorde_anterior };
      });
      await acabou;
    }
    await recados.tentar(() => api("POST", `/eventos/${evento}/palco`, { acao: "terminou", pedido: p.id }));
    if (fase === "nota") armar(); else if (pedido === p) sair();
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
  }
  const contar = () => vivo.contar(fase === "cantando"
    ? { mic: peloCelular ? "celular" : "palco", pedido: pedido?.id ?? null, tempo: agora, duracao: som?.duracao ?? 0, tocando, voz: aj.voz, instrumental: aj.instrumental, tom } : { mic: peloCelular ? "celular" : "palco", pedido: null, tocando: false });

  // -- celular de quem canta: chega só a altura da voz, sem áudio -----------------------------------
  const relogioCelular = new RelogioDoCelular();
  let doCelular: { t: number; voz: number }[] = [];
  function ouvirCelular(c: Canto) {
    if (!peloCelular || !som || !tocando || !dados) return;
    const agoraMs = performance.now(), base = relogioCelular.acertar(c.t, agoraMs), t = som.tempo - dados.musica.atraso;
    for (const [ha, voz] of c.v) doCelular.push({ t: t - (agoraMs - base + ha) / 1000, voz: voz ?? NaN });
    celularOuvido = true;
  }
  function julgar(tm: number, dt: number, voz: number) {
    juiz!.ouvir(tm, dt, voz);
    const tv = tm - juiz!.atraso, n = juiz!.notaEm(tv);
    melodiaEl?.cantar(tv, voz - tom, n, n ? juiz!.valor(distancia(voz - tom, n[2])) : 0);
  }

  // -- a cada quadro -------------------------------------------------------------------------------
  let quadro = 0, ultimo = 0, segundo = 0;
  function rodar(ms: number) {
    quadro = requestAnimationFrame(rodar);
    if (show) mostrada = show.caminho.em(performance.now() - show.ini);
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
      if (peloCelular) {
        for (const x of doCelular) julgar(x.t, 0.05, x.voz);
        doCelular = [];
      } else if (tocando) julgar(tm, dt, voz);
      melodiaEl?.passo(tm, tm - juiz.atraso - (peloCelular ? 0.25 : 0));
      // Pelo celular o fim do verso ainda está a caminho: espera um pouco antes de julgar.
      const v = tocando && temNota ? juiz.verso(tm - (peloCelular ? 0.4 : 0)) : null;
      if (v) { juizo = { texto: v.juizo, n: (juizo?.n ?? 0) + 1 }; }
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
</script>

<svelte:window onkeydown={tecla} onpointermove={() => { if (!visivel || Math.random() < 0.05) mexeu++; }} />

<main class={["noite", { "sem-cursor": fase === "cantando" && !visivel }]}>
  {#if dados?.video && fundo && aj.video && fase !== "nota"}
    <div class="fundo"><video bind:this={videoEl} src={fundo} muted playsinline preload="auto"></video></div>
    <!-- O vídeo se desfaz em pontos até a tinta, e a letra fica sempre sobre fundo liso. -->
    <div class="solo" style:translate="0 {-sobe}px"><Pontos forma="faixa" paradas={[[0, null], [1, TINTA]]} cy={0.485} tamanho={0.14} onda={0.022} /></div>
  {/if}
  <!-- A fita acompanha o palco: com o vídeo, com a fila e com a nota. Fica abaixo do texto e nunca atrás dele. -->
  <div class="horizonte">{#if aberto}<Pontos forma="faixa" paradas={FITA} cy={fase === "cantando" ? 0.85 : 0.765} tamanho={0.4} onda={fase === "cantando" ? 0.03 : 0.01} />
    {:else}<Pontos forma="capa" paradas={FAIXAS} onda={0.05} livre={abertura} />{/if}</div>

  {#if !estado}
    <section class="abrir" role="status"><span class="so-leitor">Carregando</span><span class="osso" style:height="7vw" style:width="50vw"></span></section>
  {:else if !aberto}
    <section class="abrir" bind:this={abertura}>
      <h1>{estado.evento?.nome}</h1>
      {#if liberaMic || aj.mic === "celular"}<p>Ligue o microfone antes de abrir, ou use o celular de quem canta.</p>
      {:else}<p>Neste endereço o navegador não libera o microfone. Para usar, toque em <b>Abrir Cantoria</b> no programa do PC{#if publico.startsWith("https:")}{" "}ou <a href="{publico}/palco/{evento}">abra pelo endereço seguro</a>{/if}.</p>{/if}
      <div class="lado"><button class="botao forte grande" onclick={abrir}>Abrir palco</button>
        <button class="botao grande" onclick={() => rota.ir(`/evento/${evento}`)}>Voltar ao evento</button>
        {#if guarda.baixando}<button class="botao grande" onclick={() => guarda.parar()}>Parar download</button>
        {:else if guarda.pode && faltam}<button class="botao grande" onclick={() => guarda.baixar(daFila)}>Baixar músicas</button>{/if}</div>
      {#if guarda.pode && daFila.length}<div class="guarda">
        {#if guarda.baixando}<p class="corta num">Baixando {guarda.baixando.n} de {guarda.baixando.total}{guarda.baixando.titulo ? `: ${guarda.baixando.titulo}` : ""}</p>
          <progress aria-label="Download das músicas" max={guarda.baixando.total} value={guarda.baixando.n - 1 + guarda.parte}></progress>
        {:else if guarda.falha}<p role="alert">{guarda.falha}</p>
        {:else if faltam}<p>{faltam === 1 ? "Falta baixar" : "Faltam baixar"} {quantas(faltam)} da fila para tocar sem depender da internet.</p>
        {:else}<p role="status">{daFila.length === 1 ? "A música da fila está" : `As ${daFila.length} músicas da fila estão`} neste computador.</p>{/if}
      </div>{/if}
    </section>
  {:else if fase === "cantando" && dados}
    <header>
      <div class="corta"><h2 class="corta">{dados.musica.titulo}</h2><p class="corta">{dados.musica.artista}</p></div>
      <div class="cantor"><p class="corta">{pedido?.cantor}</p></div>
    </header>
    <div class="melodia">{#if dados.notas.length}<Melodia bind:this={melodiaEl} notas={dados.notas} />{/if}
      {#if juizo}{#key juizo.n}<p class="juizo {juizo.texto === 'Perfeito' ? 'p' : ''}">{juizo.texto}</p>{/key}{/if}</div>
    <div class="versos">{#if dados.letra}<Letra bind:this={letraEl} bind:sobe letra={dados.letra} />{:else}<p class="fraco semletra">Esta música está sem letra.</p>{/if}</div>
  {:else if fase === "nota" && final}
    <section class="final">
      <p class="quem">{pedido?.cantor}</p>
      <p class="fraco">{dados?.musica.titulo}</p>
      <p class={["valor num", { revelada }]} aria-hidden="true">{Math.round(mostrada)}</p>
      <p class="so-leitor" role="status">{revelada ? `Nota ${final.nota}` : ""}</p>
      <h2>{revelada && final.posicao ? `${final.posicao}º lugar da noite` : "\u00a0"}</h2>
      <p class="recorde">{#if revelada && final.recorde && final.nota > final.recorde.nota}Novo recorde da música. O anterior era {final.recorde.nota}, de {final.recorde.cantor}.{/if}</p>
    </section>
    {#if revelada}{@render rodape()}{/if}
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
          <ol>{#each espera.slice(0, 4) as p (p.id)}
            <li class={{ primeira: p.id === proximo?.id }}><span class="capa">{#if p.dados}<img src={capa(p.dados)} alt="" />{/if}</span>
              <span class="corta"><strong>{p.cantor}</strong><br /><span class="fraco">{p.dados?.titulo ?? p.titulo}{#if p.dados && !p.dados.tocavel}, preparando{/if}</span></span></li>
          {/each}</ol>
          {#if espera.length > 4}<p class="fraco">e mais {espera.length - 4}</p>{/if}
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
          <button class="icone cheio" onclick={alternar} title={tocando ? "Pausar" : "Tocar"} aria-label={tocando ? "Pausar" : "Tocar"}>{#if tocando}<Pause fill="currentColor" />{:else}<Play fill="currentColor" />{/if}</button>
          <button class="icone" onclick={() => irPara(0)} aria-label="Recomeçar a música"><RotateCcw /></button>
          <button class="icone" onclick={pular} title="Encerrar e ir para a próxima" aria-label="Encerrar e ir para a próxima"><SkipForward /></button>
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
      <div class="corta"><p class="corta chamada">{contador ? `Em ${contador} s, ` : "Agora é a vez de "}{proximo.cantor}</p><p class="fraco corta">{proximo.dados.titulo}{proximo.dados.artista ? `, ${proximo.dados.artista}` : ""}</p>
        {#if peloCelular && proximo.dados.tem_notas}<p class="corta">Para ter nota, use o celular como microfone, na página do convite.</p>{/if}</div>
      <button class="botao forte grande" onclick={pular}><Play fill="currentColor" size={20} /> Cantar agora</button>
      {#if contador}<button class="botao grande" onclick={() => { clearInterval(relogio); contador = 0; aj.sozinho = false; }}>Parar contagem</button>{/if}
    {:else if espera.length}<p class="fraco">A próxima música ainda está sendo preparada.</p>{/if}
  </div>
{/snippet}

{#if ajustando}
  <Folha titulo="Ajustes do palco" fechar={() => (ajustando = false)}>
    <label class="campo"><span>Microfone</span>
      <select bind:value={aj.mic} onchange={ligarMic}><option value="">Padrão do computador</option><option value="celular">Celular de quem está cantando, só para a nota</option>{#each mics as m, i (m.deviceId)}<option value={m.deviceId}>{m.label || `Microfone ${i + 1}`}</option>{/each}</select></label>
    {#if micErro}<p style:color="var(--erro)">{micErro} <button class="botao" onclick={ligarMic}>Tentar de novo</button></p>
    {:else if aj.mic === "celular"}<p class="fraco">Na sua vez, a pessoa liga o microfone na página do convite, com um toque. A voz não sai em nenhuma caixa.</p>
    {:else}<div><p class="pequeno fraco">Cante para testar</p><div class="nivel"><i style:width="{Math.min(100, nivel * 100)}%"></i></div></div>{/if}
    <label class="campo"><span>Volume do microfone nas caixas</span><input type="range" min="0" max="1.5" step="0.05" bind:value={aj.retorno} oninput={() => som?.retorno(aj.retorno)} />
      <small class="fraco">Deixe em zero se o microfone já sai numa mesa ou caixa de som.</small></label>
    <div>
      <label class="marcar"><input type="checkbox" bind:checked={aj.eco} onchange={ligarMic} /><span>Cancelar a música que entra no microfone<small>Use se a nota subir sem ninguém cantar</small></span></label>
      <label class="marcar"><input type="checkbox" bind:checked={aj.sozinho} onchange={armar} /><span>Começar a próxima sozinho, em 15 segundos</span></label>
      <label class="marcar"><input type="checkbox" bind:checked={aj.video} /><span>Mostrar o vídeo no fundo</span></label>
    </div>
    <label class="campo"><span>Exigência da nota, a partir da próxima música</span><select bind:value={aj.exigencia}><option value="leve">Leve</option><option value="normal">Normal</option><option value="dura">Dura</option></select></label>
    {#if guarda.bytes}<div class="guardadas"><p>Músicas neste computador: <span class="num">{Math.max(1, Math.round(guarda.bytes / 1024 ** 2))} MB</span></p>
      <Confirmar acao="Apagar músicas baixadas" aviso="Elas continuam no NAS e podem ser baixadas de novo." fazer={() => recados.tentar(() => guarda.apagar(), "Músicas apagadas deste computador.")} /></div>{/if}
  </Folha>
{/if}

<style>
  main { position: fixed; inset: 0; overflow: hidden; background: var(--fundo); display: grid; grid-template: 100% / minmax(0, 1fr); font-size: clamp(1rem, 1.5vw, 3.5rem); }
  .sem-cursor { cursor: none; }
  main > :global(*) { grid-area: 1 / 1; }
  .fundo { position: absolute; inset: 0; animation: surge 0.8s; }
  .fundo::after { content: ""; position: absolute; inset: 0; background: linear-gradient(#07080fcc, #07080f80 26%, #07080f73 46%, #07080fa6 62%); }
  .solo, .horizonte { position: absolute; inset: 0; }
  .solo { transition: translate 0.5s var(--sai); }
  .solo::after { content: ""; position: absolute; inset: 99.5% 0 auto; height: 50%; background: var(--fundo); }
  .fundo video { width: 100%; height: 100%; object-fit: cover; display: block; }
  @keyframes surge { from { opacity: 0; } }
  section, header, .melodia, .versos, .rodape, .barra { position: relative; }
  .grande { min-height: 3.4em; padding: 0 1.8em; font-size: 1em; }

  .lado { display: flex; flex-wrap: wrap; gap: 0.8em; }
  .abrir { align-self: center; justify-self: start; padding: 0 5vw; display: grid; justify-items: start; gap: 24px; min-width: min(62vw, 100%); max-width: max(900px, 66vw); }
  .abrir h1 { font-size: clamp(2.5rem, 7vw, 6rem); }

  .guarda { width: 100%; height: calc(1.5em + 16px); }
  .guarda progress { appearance: none; display: block; width: 100%; height: 8px; margin-top: 8px; border: 0; border-radius: 4px; overflow: hidden; background: var(--mais); }
  .guarda progress::-webkit-progress-bar { background: var(--mais); }
  .guarda progress::-webkit-progress-value { background: var(--laranja); }
  .guarda progress::-moz-progress-bar { background: var(--laranja); }
  .guardadas { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }

  header { align-self: start; display: flex; justify-content: space-between; gap: 5vw; padding: 3.5vh 5vw; text-shadow: 0 1px 8px #07080faa; }
  header h2 { font-size: 1.7em; padding-bottom: 0.1em; }
  .cantor { text-align: right; flex: none; max-width: 40%; font-weight: 650; }
  .melodia { align-self: start; margin-top: 17vh; height: 31vh; padding: 0 2vw; }
  .juizo { position: absolute; left: 28%; top: 100%; translate: -50% 0; font: 700 2em var(--titulo); color: var(--creme); animation: juizo 1.4s var(--sai) both; text-shadow: 0 2px 10px #07080faa; }
  .juizo.p { color: var(--laranja); }
  @keyframes juizo { 0% { opacity: 0; scale: 0.7; } 15%, 65% { opacity: 1; scale: 1; } 100% { opacity: 0; translate: -50% -30%; } }
  .versos { align-self: end; padding: 0 5vw 14vh; }
  .semletra { text-align: center; }

  .saguao { display: grid; grid-template-columns: minmax(0, 5fr) minmax(0, 6fr); gap: 6vw; padding: 5vh 5vw 28vh; align-items: center; height: 100%; }
  .saguao h1 { font-size: clamp(2.25rem, 4.6vw, 8rem); margin-bottom: 3vh; }
  .qr { width: min(31vh, 100%); margin-bottom: 2vh; }
  .codigo { font-family: var(--titulo); letter-spacing: 0.1em; color: var(--laranja); }
  .lista h2 { font-size: 1.5em; margin-bottom: 0.8em; }
  .lista li { display: flex; align-items: center; gap: 1.1em; padding: 0.45em 0; }
  .lista strong { font-size: 1.2em; }
  .lista .corta { line-height: 1.35; }
  .primeira strong { color: var(--laranja); }
  .capa { width: 6.4em; height: 3.6em; flex: none; background: var(--mais); border-radius: var(--r-p); overflow: hidden; }
  .capa img { width: 100%; height: 100%; object-fit: cover; display: block; }

  .rodape { align-self: end; display: flex; align-items: center; gap: 1em; margin: 0 5vw 9.5vh; padding: 0.9em 0.9em 0.9em 1.5em; background: var(--fundo); border-radius: var(--r-g); }
  .rodape:not(:has(*)) { display: none; }
  .rodape .botao { background: var(--creme); color: var(--tinta); }
  .rodape .botao:not(.forte) { background: var(--mais); color: var(--creme); }
  .chamada { font: 700 1.7em var(--titulo); }
  .rodape .corta:first-child { flex: 1; }

  .final { display: grid; align-content: center; justify-items: center; text-align: center; padding: 5vh 5vw 22vh; height: 100%; }
  .quem { font: 700 2em var(--titulo); }
  .valor { font: 700 clamp(6rem, min(24vw, 42vh), 40rem)/1 var(--titulo); letter-spacing: -0.05em; }
  .revelada { color: var(--laranja); animation: bate 0.5s var(--sai); }
  .final h2 { font-size: 2.2em; margin: 0.6em 0 0.2em; }
  .recorde { min-height: 1.5em; }
  @keyframes bate { 35% { scale: 1.1; } }

  .barra { align-self: end; justify-self: center; width: min(1200px, 94vw); margin-bottom: 2vh; transition: opacity 0.3s, translate 0.3s var(--sai); font-size: 1rem; }
  .barra:not(:has(.tempo)) { width: auto; justify-self: end; margin-right: 5vw; }
  .barra { background: #07080fe6; border-radius: var(--r-g); padding: 4px; }
  .barra:has(.tempo) { padding: 8px 16px; }
  .some { opacity: 0; translate: 0 20px; pointer-events: none; }
  .some:focus-within { opacity: 1; translate: 0; pointer-events: auto; }
  .tempo { display: flex; gap: 12px; align-items: center; }
  .botoes { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .cheio { background: var(--creme); color: var(--tinta); }
  .grupo { display: flex; align-items: center; }
  .grupo .num { min-width: 7.5em; text-align: center; font-weight: 650; }
  .faixa { display: flex; align-items: center; gap: 8px; font-weight: 650; margin-left: 8px; }
  .faixa input { width: 110px; }
  .fim { margin-left: auto; display: flex; }
  .nivel { height: 8px; margin-top: 8px; border-radius: 4px; background: var(--mais); overflow: hidden; }
  .nivel i { display: block; height: 100%; background: var(--azul); }
  .caiu { position: absolute; top: 2vh; justify-self: center; background: #a3201a; padding: 8px 16px; border-radius: 99px; }
  @media (max-width: 800px) {
    .saguao { grid-template-columns: minmax(0, 1fr); align-content: center; overflow-y: auto; gap: 24px; }
    /* Sem espaço para a fila inteira: o rodapé já diz quem é a próxima pessoa. */
    .saguao { padding-bottom: 42vh; }
    .qr { width: min(28vh, 100%); }
    .recorde { min-height: 3em; }
    .saguao .lista { display: none; }
    .rodape { flex-wrap: wrap; }
    .rodape .corta:first-child { flex: 1 0 100%; }
    .rodape p:not(.chamada) { white-space: normal; }
  }
</style>
