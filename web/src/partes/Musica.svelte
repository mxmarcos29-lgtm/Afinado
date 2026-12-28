<script lang="ts">
  import type { Snippet } from "svelte";
  import { capa, situacao, tempo, type Musica, type Video } from "../lib/api";

  /** Uma música numa lista. Sempre duas linhas de texto: o preparo ocupa o lugar do artista e nada pula quando termina. */
  let { m = null, v, titulo = "", quem = "", numero = 0, clicar, aberto, fim }: {
    m?: Musica | null; v?: Video; titulo?: string; quem?: string; numero?: number; clicar?: () => void; aberto?: boolean; fim?: Snippet;
  } = $props();
  const s = $derived(v ? null : situacao(m));
  const arte = $derived(m ?? v);
</script>

{#snippet corpo()}
  <span class="capa">
    {#if arte}<img src={capa(arte)} alt="" loading="lazy" />{/if}
    {#if numero}<b class="num">{numero}</b>{/if}
  </span>
  <span class="texto">
    <strong class={v ? "duas" : "corta"}>{m?.titulo ?? v?.titulo ?? titulo}</strong>
    <span class={["pequeno fraco", { corta: s?.tom !== "erro" }]}>
      {#if quem}<em>{quem}</em>{/if}{#if s && s.tom !== "ok"}<span class={s.tom}>{s.texto}</span>{:else}{m?.artista ?? v?.canal ?? ""}{#if arte?.duracao}<span class="num dur">{tempo(arte.duracao)}</span>{/if}{/if}
    </span>
    {#if v?.karaoke}<span class="pequeno">Sem voz: não dá nota</span>{/if}
  </span>
  {@render fim?.()}
{/snippet}

{#if clicar}<button class="linha toda" aria-expanded={aberto} onclick={clicar}>{@render corpo()}</button>{:else}<div class="linha">{@render corpo()}</div>{/if}

<style>
  .linha { display: flex; align-items: center; gap: 12px; min-width: 0; }
  div.linha { padding: 8px 0; }
  .capa { position: relative; flex: none; width: 96px; height: 54px; border-radius: var(--r-p); overflow: hidden; background: var(--mais); }
  .capa img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .capa b { position: absolute; inset: 0; display: grid; place-items: center; background: #07080fb8; color: var(--creme); font: 700 1.5rem var(--titulo); }
  .texto { display: grid; min-width: 0; flex: 1; }
  strong { font-weight: 700; }
  .duas { display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; line-height: 1.3; }
  em { font-style: normal; color: var(--texto); font-weight: 650; margin-right: 8px; }
  .dur { margin-left: 8px; }
  .erro { color: var(--erro); }
</style>
