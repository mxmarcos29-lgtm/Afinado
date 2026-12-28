<script lang="ts">
  import { api } from "../lib/api";
  import { recados, rota } from "../lib/rota.svelte";
  import Ajustes from "./Ajustes.svelte";
  import Biblioteca from "./Biblioteca.svelte";
  import Evento from "./Evento.svelte";
  import Eventos from "./Eventos.svelte";

  let { partes, sair }: { partes: string[]; sair: () => Promise<void> } = $props();
  const tela = $derived(partes[0] ?? "");
  const MENU = [["", "Eventos"], ["musicas", "Músicas"], ["ajustes", "Ajustes"]] as const;
  const deixar = () => recados.tentar(async () => { await api("POST", "/sair"); await sair(); rota.ir("/"); });
</script>

<header>
  <a class="marca" href="/" onclick={(e) => { e.preventDefault(); rota.ir("/"); }}><img src="/icone.svg" alt="" width="32" height="32" /><span>Cantoria</span></a>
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
  header { position: sticky; top: 0; z-index: 10; display: flex; align-items: center; gap: 28px; padding: 10px max(20px, calc(50vw - 540px)); background: #0b0c0ef2; }
  .marca { display: flex; align-items: center; gap: 10px; font: 800 1.125rem var(--titulo); text-decoration: none; }
  nav { display: flex; gap: 4px; }
  nav a { padding: 10px 12px; font-weight: 650; text-decoration: none; color: var(--fraco); border-radius: 10px; }
  nav a[aria-current] { color: #fff; box-shadow: inset 0 -2px var(--manga); border-radius: 0; }
  main { max-width: 1120px; margin: 0 auto; padding: 24px 20px 96px; }
  @media (max-width: 520px) { .marca span { display: none; } header { gap: 12px; } }
</style>
