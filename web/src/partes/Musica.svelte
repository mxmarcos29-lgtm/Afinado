<script lang="ts">
  import type { Snippet } from "svelte";
  import { capa, situacao, tempo, type Musica } from "../lib/api";

  /** Uma música numa lista: capa inclinada, título, quem canta e como está o preparo. */
  let { m, titulo = "", quem = "", numero = 0, clicar, acoes, mostrarPronta = false }: {
    m: Musica | null; titulo?: string; quem?: string; numero?: number; clicar?: () => void; acoes?: Snippet; mostrarPronta?: boolean;
  } = $props();
  const s = $derived(situacao(m));
</script>

{#snippet corpo()}
  <span class="capa">
    {#if m}<img src={capa(m)} alt="" loading="lazy" />{/if}
    {#if numero}<b class="num">{numero}</b>{/if}
  </span>
  <span class="texto">
    <strong class="corta">{m?.titulo ?? titulo}</strong>
    <span class="corta pequeno fraco">{#if quem}<em>{quem}</em>{/if}{m?.artista ?? ""}{#if m?.duracao}<span class="num dur">{tempo(m.duracao)}</span>{/if}</span>
    {#if s.tom !== "ok" || mostrarPronta}
      <span class="pequeno situacao {s.tom}">{s.texto}{#if m?.tocavel && s.tom === "anda"}. Já dá para cantar com a voz original{/if}</span>
    {/if}
  </span>
{/snippet}

<li>
  {#if clicar}<button class="linha" onclick={clicar}>{@render corpo()}</button>{:else}<div class="linha">{@render corpo()}</div>{/if}
  {@render acoes?.()}
</li>

<style>
  li { display: flex; align-items: center; gap: 4px; min-width: 0; }
  .linha { display: flex; align-items: center; gap: 14px; flex: 1; min-width: 0; text-align: left; padding: 8px 0; }
  .capa { position: relative; flex: none; width: 76px; height: 54px; background: var(--mais); clip-path: polygon(14% 0, 100% 0, 86% 100%, 0 100%); }
  .capa img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .capa b { position: absolute; inset: 0; display: grid; place-items: center; background: #07080fb8; color: var(--creme); font: 700 1.5rem var(--titulo); }
  .texto { display: grid; min-width: 0; flex: 1; }
  strong { font-weight: 700; }
  em { font-style: normal; color: var(--destaque); font-weight: 650; }
  em::after { content: ""; display: inline-block; width: 8px; }
  .dur { margin-left: 8px; }
  .anda { color: var(--fraco); }
  .ok { color: var(--destaque); }
  .erro { color: var(--erro); }
</style>
