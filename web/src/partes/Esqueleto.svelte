<script lang="ts">
  /** Lugar das linhas que ainda vão chegar, com as mesmas medidas de Musica.svelte. */
  let { linhas = 5, capa = true }: { linhas?: number; capa?: boolean } = $props();
</script>

<div role="status"><span class="so-leitor">Carregando</span>
  {#each { length: linhas } as _, i (i)}
    <div class="linha">{#if capa}<span class="osso capa"></span>{/if}<span class="texto"><span class="osso" style:width="{[62, 48, 70][i % 3]}%"></span><span class="osso" style:width="{[34, 40, 28][i % 3]}%"></span></span></div>
  {/each}
</div>

<style>
  .linha { display: flex; align-items: center; gap: 12px; padding: 8px 0; }
  .capa { width: 96px; height: 54px; flex: none; }
  .texto { display: grid; gap: 8px; flex: 1; }
  .texto .osso { height: 14px; }
</style>
