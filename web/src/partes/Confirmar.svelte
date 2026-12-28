<script lang="ts">
  /** Ação sem volta: o segundo passo abre no mesmo lugar, sem janela por cima da janela. */
  let { acao, aviso, fazer }: { acao: string; aviso: string; fazer: () => void } = $props();
  let certeza = $state(false);
</script>

{#if certeza}
  <div role="group" aria-label={acao} {@attach (d: HTMLElement) => d.scrollIntoView({ block: "nearest" })}>
    <p>{aviso}</p>
    <button class="botao" {@attach (b: HTMLElement) => b.focus({ preventScroll: true })} onclick={() => (certeza = false)}>Cancelar</button>
    <button class="botao perigo" onclick={fazer}>{acao}</button>
  </div>
{:else}<button class="botao" onclick={() => (certeza = true)}>{acao}</button>{/if}

<style>
  div { scroll-margin: 24px; flex: 1 0 100%; display: flex; flex-wrap: wrap; gap: 8px; padding: 16px; border-radius: var(--r-m); background: var(--mais); }
  p { flex: 1 0 100%; }
  div .botao { background: var(--alto); }
</style>
