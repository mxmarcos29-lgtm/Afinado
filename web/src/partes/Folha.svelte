<script lang="ts">
  import X from "@lucide/svelte/icons/x";
  import type { Snippet } from "svelte";

  let { titulo, fechar, children, larga = false }: { titulo: string; fechar: () => void; children: Snippet; larga?: boolean } = $props();
  let d: HTMLDialogElement;
  $effect(() => { d.showModal(); return () => d.close(); });
</script>

<dialog bind:this={d} class={{ larga }} onclose={fechar} onclick={(e) => { if (e.target === d) fechar(); }} aria-label={titulo}>
  <div class="dentro">
    <header><h2>{titulo}</h2><button class="icone" onclick={fechar} aria-label="Fechar"><X /></button></header>
    {@render children()}
  </div>
</dialog>

<style>
  dialog { border: 0; padding: 0; color: var(--texto); background: var(--alto); width: 100%; max-width: 480px; max-height: 88dvh; margin: auto auto 0; border-radius: var(--r-g) var(--r-g) 0 0; overflow-y: auto; overscroll-behavior: contain; animation: sobe 0.3s var(--sai); }
  .larga { max-width: 720px; }
  dialog::backdrop { background: #07080fb3; animation: some 0.2s; }
  .dentro { padding: 16px var(--margem) calc(24px + env(safe-area-inset-bottom)); display: grid; grid-template-columns: minmax(0, 1fr); gap: 24px; }
  header { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
  header .icone { margin: -8px -8px -8px 0; }
  @keyframes sobe { from { translate: 0 60px; opacity: 0; } }
  @keyframes some { from { opacity: 0; } }
  @media (min-width: 720px) { .dentro { padding: 24px; } dialog { margin: auto; border-radius: var(--r-g); } }
</style>
