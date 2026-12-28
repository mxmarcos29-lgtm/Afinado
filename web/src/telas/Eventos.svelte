<script lang="ts">
  import ChevronRight from "@lucide/svelte/icons/chevron-right";
  import Plus from "@lucide/svelte/icons/plus";
  import { api, dia, ler, type Evento } from "../lib/api";
  import { recados, rota } from "../lib/rota.svelte";
  import Esqueleto from "../partes/Esqueleto.svelte";
  import Folha from "../partes/Folha.svelte";

  let eventos = $state.raw<Evento[] | null>(null);
  let criando = $state(false), nome = $state(""), data = $state("");
  recados.tentar(async () => { eventos = await ler("/eventos"); });
  const criar = () => recados.tentar(async () => {
    const r = await api<{ id: number }>("POST", "/eventos", { nome, ...(data ? { data } : {}) });
    rota.ir(`/evento/${r.id}`);
  });
</script>

<div class="topo"><h1>Eventos</h1><button class="botao forte" onclick={() => (criando = true)}><Plus size={20} /> Novo evento</button></div>
{#if !eventos}<Esqueleto linhas={3} capa={false} />
{:else if !eventos.length}<p class="fraco">Crie um evento para receber os pedidos de música.</p>{/if}
<ul>{#each eventos ?? [] as e (e.id)}
  <li><a class="toda" href="/evento/{e.id}" onclick={(x) => { x.preventDefault(); rota.ir(`/evento/${e.id}`); }}>
    <span class="nome"><strong>{e.nome}</strong><span class="fraco">{[dia(e.data), `${e.pedidos} ${e.pedidos === 1 ? "música" : "músicas"}`].filter(Boolean).join(", ")}</span></span>
    {#if e.estado === "ao_vivo"}<b>Ao vivo</b>{:else if e.estado === "encerrado"}<span class="fraco">Encerrado</span>{/if}
    <ChevronRight size={20} />
  </a></li>
{/each}</ul>

{#if criando}
  <Folha titulo="Novo evento" fechar={() => (criando = false)}>
    <form onsubmit={(e) => { e.preventDefault(); criar(); }}>
      <label class="campo"><span>Nome</span><!-- svelte-ignore a11y_autofocus --><input bind:value={nome} maxlength="80" required autofocus /></label>
      <label class="campo"><span>Data (opcional)</span><input type="date" bind:value={data} /></label>
      <button class="botao forte" disabled={!nome.trim()}>Criar evento</button>
    </form>
  </Folha>
{/if}

<style>
  .topo { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 16px; }
  a { display: flex; align-items: center; gap: 12px; }
  .nome { display: grid; min-width: 0; flex: 1; }
  strong { font: 650 1.375rem/1.25 var(--titulo); }
  b { color: var(--destaque); }
  a :global(svg) { color: var(--fraco); flex: none; }
  form { display: grid; gap: 16px; }
</style>
