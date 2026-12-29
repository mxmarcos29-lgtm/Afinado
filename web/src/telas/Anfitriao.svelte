<script lang="ts">
  import { api } from "../lib/api";
  import { AZUL, TINTA } from "../lib/cores";
  import { recados, rota } from "../lib/rota.svelte";
  import Pontos from "../partes/Pontos.svelte";
  import Ajustes from "./Ajustes.svelte";
  import Biblioteca from "./Biblioteca.svelte";
  import Evento from "./Evento.svelte";
  import Eventos from "./Eventos.svelte";

  let { partes, sair }: { partes: string[]; sair: () => Promise<void> } = $props();
  const tela = $derived(partes[0] ?? "");
  const MENU = [["", "Eventos"], ["musicas", "Músicas"], ["ajustes", "Ajustes"]] as const;
  const deixar = () => recados.tentar(async () => { await api("POST", "/sair"); await sair(); rota.ir("/"); });
</script>

<header class="noite">
  <div class="borda"><Pontos paradas={[[0, null], [0.6, AZUL], [1, TINTA]]} inverte cela={14} /></div>
  <a class="marca" href="/" onclick={(e) => { e.preventDefault(); rota.ir("/"); }}><img src="/marca.svg" alt="" width="31" height="24" /><span>Cantoria</span></a>
  <nav>{#each MENU as [c, nome] (c)}
    <a href="/{c}" aria-current={tela === c || (c === "" && tela === "evento") ? "page" : undefined} onclick={(e) => { e.preventDefault(); rota.ir("/" + c); }}>{nome}</a>
  {/each}</nav>
</header>
<main>
  {#if tela === "evento" && Number(partes[1])}{#key partes[1]}<Evento id={Number(partes[1])} />{/key}
  {:else if tela === "musicas"}<Biblioteca />
  {:else if tela === "ajustes"}<Ajustes sair={deixar} />
  {:else}<Eventos />{/if}
</main>

<style>
  header { position: sticky; top: 0; z-index: 10; display: flex; align-items: center; gap: 24px; padding: 8px max(var(--margem), calc(50vw - 540px)); background: var(--tinta); }
  .borda { position: absolute; inset: 100% 0 auto; height: 56px; pointer-events: none; }
  .marca { display: flex; align-items: center; gap: 8px; min-width: 44px; min-height: 44px; font: 650 1.125rem var(--titulo); text-decoration: none; }
  nav { display: flex; gap: 4px; }
  nav a { padding: 12px; font-weight: 650; text-decoration: none; color: var(--creme); border-radius: var(--r-p); }
  nav a[aria-current] { color: var(--creme); box-shadow: inset 0 -2px var(--laranja); border-radius: 0; }
  main { max-width: calc(1080px + 2 * var(--margem)); margin: 0 auto; padding: 80px var(--margem) 96px; }
  @media (max-width: 520px) { .marca span { display: none; } header { gap: 12px; } }
</style>
