<script lang="ts">
  import type { Snippet } from "svelte";
  /** Ações de uma linha. Nasce do canto da linha, fecha com Esc ou tocando fora. */
  let { fechar, children }: { fechar: () => void; children: Snippet } = $props();
  let el: HTMLElement;
  $effect(() => {
    el.scrollIntoView({ block: "nearest" });
    el.querySelector<HTMLElement>("button:not(:disabled)")?.focus({ preventScroll: true });
  });
  function tecla(e: KeyboardEvent) {
    if (e.key !== "Escape") return;
    el.parentElement?.querySelector("button")?.focus();
    fechar();
  }
</script>

<svelte:window onkeydown={tecla} onpointerdown={(e) => { if (!el.parentElement?.contains(e.target as Node)) fechar(); }} />

<div bind:this={el}>{@render children()}</div>

<style>
  div { position: absolute; z-index: 6; top: calc(100% - 4px); right: 0; min-width: 224px; padding: 4px; border-radius: var(--r-m); background: var(--alto); box-shadow: 0 8px 24px #07080f40, 0 0 0 1px var(--linha); transform-origin: top right; animation: nasce 0.15s var(--sai); scroll-margin: 16px; }
  @keyframes nasce { from { opacity: 0; transform: scale(0.95); } }
  div :global(button) { display: flex; align-items: center; gap: 12px; width: 100%; min-height: 44px; padding: 0 12px; border-radius: var(--r-p); font-weight: 600; text-align: left; }
  div :global(button.perigo) { color: var(--erro); }
  @media (hover: hover) { div :global(button:hover:not(:disabled)) { background: var(--mais); } }
</style>
