<script module lang="ts">
  // Quem já ligou uma vez não precisa tocar de novo na próxima música.
  let jaLigou = false;
  // Um só para a noite toda: o iPhone só destrava o áudio com um toque, e um contexto novo pediria outro.
  let ctx: AudioContext | null = null;
</script>

<script lang="ts">
  import Mic from "@lucide/svelte/icons/mic";
  import { onDestroy } from "svelte";
  import { Afinador } from "../lib/afinador";
  import type { Vivo } from "../lib/vivo.svelte";

  /** O celular vira microfone só para a nota. A altura da voz é medida aqui; nenhum áudio sai do aparelho. */
  let { vivo, minhaVez }: { vivo: Vivo; minhaVez: boolean } = $props();
  let ligado = $state(false), abrindo = $state(false), erro = $state(""), nivel = $state(0);
  let fluxo: MediaStream | null = null, relogio = 0, tela: WakeLockSentinel | null = null;

  async function ligar(sozinho = false) {
    if (ligado || abrindo) return;
    erro = "";
    abrindo = true;
    await abrir(sozinho);
    abrindo = false;
  }
  async function abrir(sozinho: boolean) {
    if (!navigator.mediaDevices) { erro = "O navegador só libera o microfone em endereço https. Abra o evento pelo link do convite."; return; }
    try {
      ctx ??= new AudioContext();
      fluxo = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
      // Sem um toque antes, alguns navegadores deixam o áudio parado: aí volta o botão.
      await Promise.race([ctx.resume(), new Promise((r) => setTimeout(r, 1500))]);
      if (saiu || ctx.state !== "running") { desligar(); return; }
    } catch (e) {
      desligar();
      if (sozinho) return;
      erro = (e as Error).name === "NotAllowedError" ? "O microfone está bloqueado para este site. Toque no cadeado ao lado do endereço, libere o microfone e tente de novo." : "Não consegui abrir o microfone deste celular.";
      return;
    }
    const ana = new AnalyserNode(ctx, { fftSize: 4096 }), x = new Float32Array(4096);
    ctx.createMediaStreamSource(fluxo).connect(ana);
    const afinador = new Afinador(ctx.sampleRate), meio = (2048 / ctx.sampleRate) * 1000;
    let pico = 0, junta: { quando: number; voz: number | null }[] = [];
    relogio = window.setInterval(() => {
      ana.getFloatTimeDomainData(x);
      // A música da sala também entra. Quem segura o celular soa bem mais forte: o que for fraco perto disso não conta.
      const voz = afinador.medir(x, Math.max(0.006, pico * 0.18));
      pico = Math.max(afinador.nivel, pico * 0.9975);
      nivel = Math.max(Math.min(1, afinador.nivel * 6), nivel * 0.8);
      const agora = performance.now();
      junta.push({ quando: agora - meio, voz: Number.isNaN(voz) ? null : Math.round(voz * 100) / 100 });
      if (junta.length < 2) return;
      if (minhaVez && vivo.tocando?.tocando) vivo.cantar({ t: agora, v: junta.map((j) => [Math.round(agora - j.quando), j.voz]) });
      junta = [];
    }, 50);
    fluxo.getAudioTracks()[0]?.addEventListener("ended", () => { if (ligado) { desligar(); erro = "O microfone foi desligado pelo celular. Toque para ligar de novo."; } });
    ligado = jaLigou = true;
    acordar();
  }
  const acordar = () => navigator.wakeLock?.request("screen").then((t) => { if (ligado) tela = t; else void t.release(); }).catch(() => {});
  function voltou() {
    if (document.hidden || !ligado) return;
    void ctx?.resume();
    acordar();
  }
  function desligar() {
    clearInterval(relogio);
    fluxo?.getTracks().forEach((t) => t.stop());
    void tela?.release();
    fluxo = tela = null;
    ligado = false;
  }
  let saiu = false;
  onDestroy(() => { saiu = true; desligar(); });
  async function religar() {
    const p = await navigator.permissions?.query({ name: "microphone" as PermissionName }).catch(() => null);
    if (!saiu && (jaLigou || p?.state === "granted")) ligar(true);
  }
  religar();
</script>

<svelte:document onvisibilitychange={voltou} />

{#if ligado}
  <div>
    <div class="nivel" aria-hidden="true"><i style:width="{nivel * 100}%"></i></div>
    <div class="lado"><p><strong>{minhaVez ? "Ouvindo você." : "Microfone pronto."}</strong>{#if minhaVez}{" "}Segure perto da boca.{/if}</p>
      <button aria-label="Desligar o microfone" onclick={() => { jaLigou = false; desligar(); }}>Desligar</button></div>
  </div>
{:else}
  <div>
    <button class="botao" disabled={abrindo} onclick={() => ligar()}><Mic size={20} /> Usar celular como microfone</button>
    <p class={{ erro }} role={erro ? "alert" : undefined}>{erro || "Só para a nota. A voz não é tocada nem gravada."}</p>
  </div>
{/if}

<style>
  div { display: grid; gap: 8px; }
  .botao { min-height: 48px; background: var(--tinta); color: var(--creme); }
  .nivel { height: 8px; border-radius: 4px; background: #07080f2e; overflow: hidden; }
  .nivel i { display: block; height: 100%; background: var(--tinta); transition: width 60ms linear; }
  .lado { display: flex; align-items: center; justify-content: space-between; }
  .lado button { min-height: 44px; margin-right: -8px; padding: 0 8px; font-weight: 700; text-decoration: underline; text-underline-offset: 4px; }
  .erro { font-weight: 650; }
</style>
