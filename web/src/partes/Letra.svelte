<script lang="ts">
  import type { Letra, Verso } from "../lib/api";

  /** Dois versos por vez, preenchidos palavra por palavra. */
  let { letra, atraso = 0 }: { letra: Letra | null; atraso?: number } = $props();
  const versos = $derived(letra?.linhas ?? []);
  // Um tamanho só para a música toda, em que quase todo verso cabe numa linha.
  const maior = $derived.by(() => {
    const t = versos.map((v) => v.palavras.reduce((s, p) => s + p[0].length + 1, 0)).sort((a, b) => a - b);
    return Math.max(24, Math.min(48, t[Math.floor(t.length * 0.9)] ?? 24));
  });
  let i = $state(0);
  let contagem = $state(0);
  let raiz: HTMLElement;

  // Os versos se revezam em cima e embaixo: o próximo já está na tela antes de o atual acabar.
  const cima = $derived(i % 2 === 0 ? i : i + 1);
  const baixo = $derived(i % 2 === 0 ? i + 1 : i);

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
  const par = $derived([cima, baixo].map((n) => ({ n, v: versos[n] as Verso | undefined })));
</script>

<div class="letra" bind:this={raiz} style:--maior={maior}>
  <div class="contagem" aria-hidden="true">{#each [3, 2, 1] as n (n)}<i class={{ acesa: contagem >= n }}></i>{/each}</div>
  {#each par as { n, v }, lado (lado)}
    <div class={["verso", { direita: lado === 1, futuro: n > i }]}>
      {#if v}{#key n}<p>
        {#each v.palavras as p, k (k)}<span data-ini={p[1]} data-fim={p[2]}>{p[0]}</span>{" "}{/each}
      </p>{/key}{/if}
    </div>
  {/each}
</div>

<style>
  .letra { position: relative; display: grid; gap: 1.6vh; font: 700 clamp(1.75rem, min(5.4vw, 172vw / var(--maior)), 10rem) / 1.12 var(--titulo); letter-spacing: -0.035em; }
  .verso { min-height: 1.12em; display: flex; }
  .direita { justify-content: flex-end; text-align: right; }
  p { max-width: 94%; animation: aparece 0.35s var(--sai); text-wrap: balance; }
  .futuro { opacity: 0.62; }
  .verso { transition: opacity 0.25s; }
  span {
    --p: 0%;
    color: transparent; background: linear-gradient(90deg, var(--laranja) var(--p), var(--creme) var(--p)); background-clip: text; -webkit-background-clip: text;
    filter: drop-shadow(0 0.03em 0.05em #07080fcc); padding: 0.06em 0.02em 0.16em; margin: -0.06em -0.02em -0.16em;
  }
  .contagem { position: absolute; bottom: calc(100% + 1vh); display: flex; gap: 0.25em; }
  .contagem i { width: 0.26em; height: 0.26em; border-radius: 50%; background: var(--laranja); opacity: 0; scale: 0.4; transition: 0.2s var(--sai); }
  .contagem .acesa { opacity: 1; scale: 1; }
  @keyframes aparece { from { opacity: 0; translate: 0 0.25em; } }
</style>
