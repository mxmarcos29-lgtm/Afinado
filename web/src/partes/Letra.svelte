<script lang="ts">
  import { fade } from "svelte/transition";
  import type { Letra, Verso } from "../lib/api";

  /** O verso da vez no meio, preenchido palavra por palavra, e o próximo logo abaixo, menor. */
  let { letra, atraso = 0, sobe = $bindable(0) }: { letra: Letra | null; atraso?: number; /** Quanto o verso da vez passa de uma linha, em pixels. */ sobe?: number } = $props();
  const versos = $derived(letra?.linhas ?? []);
  // Um tamanho só para a música toda, em que quase todo verso cabe numa linha.
  const maior = $derived.by(() => {
    const t = versos.map((v) => v.palavras.reduce((s, p) => s + p[0].length + 1, 0)).sort((a, b) => a - b);
    return Math.max(24, Math.min(48, t[Math.floor(t.length * 0.9)] ?? 24));
  });
  let i = $state(0);
  let contagem = $state(0);
  let raiz: HTMLElement;

  export function passo(t0: number) {
    const t = t0 - atraso;
    let k = i;
    while (k > 0 && versos[k]! && t < versos[k - 1]!.fim) k--;
    while (k + 1 < versos.length && t > Math.min(versos[k]!.fim + 0.6, versos[k + 1]!.ini - 0.15) && t > versos[k]!.fim) k++;
    if (k !== i) i = k;
    const v = versos[k];
    const falta = v ? v.ini - t : 0;
    const pausa = v ? v.ini - (versos[k - 1]?.fim ?? 0) : 0;
    contagem = pausa > 4 && falta > 0 && falta <= 3 ? Math.ceil(falta) : 0;
    if (!raiz) return;
    for (const el of raiz.querySelectorAll<HTMLElement>("[data-ini]")) {
      const a = +el.dataset.ini!, b = +el.dataset.fim!;
      el.style.setProperty("--p", `${Math.round(100 * Math.min(1, Math.max(0, (t - a) / Math.max(0.05, b - a))))}%`);
    }
  }
  $effect(() => { void letra; i = 0; });
  $effect(() => {
    const p = raiz.querySelector<HTMLElement>(`[data-n="${i}"] p`); // o verso que está saindo ainda fica um instante na tela
    if (!p) { sobe = 0; return; }
    const olha = new ResizeObserver(() => {
      const linha = parseFloat(getComputedStyle(p).lineHeight), mais = p.offsetHeight - linha;
      sobe = mais > linha / 2 ? mais : 0;
    });
    olha.observe(p);
    return () => olha.disconnect();
  });
  const par = $derived([i, i + 1].filter((n) => versos[n]).map((n) => ({ n, v: versos[n] as Verso })));
</script>

<div class="letra" bind:this={raiz} style:--maior={maior}>
  {#each par as { n, v } (n)}
    <div class={["verso", { futuro: n > i }]} data-n={n} out:fade={{ duration: 200 }}>
      {#if n === i}<div class="contagem" aria-hidden="true">{#each [3, 2, 1] as c (c)}<i class={{ acesa: contagem >= c }}></i>{/each}</div>{/if}
      <p>{#each v.palavras as p, k (k)}<span data-ini={p[1]} data-fim={p[2]}>{p[0]}</span>{" "}{/each}</p>
    </div>
  {/each}
</div>

<style>
  /* A linha entre o verso da vez e o próximo não sai do lugar: um cresce para cima, o outro para baixo. */
  .letra { --linha: 2.4em; position: relative; height: 4.2em; font: 700 clamp(1.75rem, min(5.4vw, 172vw / var(--maior)), 10rem) / 1.12 var(--titulo); letter-spacing: -0.035em; text-align: center; }
  .verso { position: absolute; inset: var(--linha) 0 auto; translate: 0 -100%; transform-origin: top; transition: translate 0.35s var(--sai), scale 0.35s var(--sai), opacity 0.35s; }
  .futuro { translate: 0 0.3em; scale: 0.7; opacity: 0.62; animation: aparece 0.35s var(--sai); }
  p { text-wrap: balance; }
  span {
    --p: 0%;
    color: transparent; background: linear-gradient(90deg, var(--laranja) var(--p), var(--creme) var(--p)); background-clip: text; -webkit-background-clip: text;
    filter: drop-shadow(0 0.03em 0.05em #07080fcc); padding: 0.06em 0.02em 0.16em; margin: -0.06em -0.02em -0.16em;
  }
  .contagem { position: absolute; bottom: calc(100% + 1vh); width: 100%; display: flex; justify-content: center; gap: 0.25em; }
  .contagem i { width: 0.26em; height: 0.26em; border-radius: 50%; background: var(--laranja); opacity: 0; scale: 0.4; transition: 0.2s var(--sai); }
  .contagem .acesa { opacity: 1; scale: 1; }
  @keyframes aparece { from { opacity: 0; } }
</style>
