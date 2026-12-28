<script lang="ts">
  import Plus from "@lucide/svelte/icons/plus";
  import { api, dia, ler, type Evento } from "../lib/api";
  import { recados, rota } from "../lib/rota.svelte";
  import Folha from "../partes/Folha.svelte";

  let eventos = $state.raw<Evento[] | null>(null);
  let criando = $state(false), nome = $state(""), data = $state("");
  recados.tentar(async () => { eventos = await ler("/eventos"); });
  const criar = () => recados.tentar(async () => {
    const r = await api<{ id: number }>("POST", "/eventos", { nome, ...(data ? { data } : {}) });
    rota.ir(`/evento/${r.id}`);
  });
  const SIT = { aberto: "Recebendo pedidos", ao_vivo: "Ao vivo", encerrado: "Encerrado" };
</script>

<div class="topo"><h1>Eventos</h1><button class="botao forte" onclick={() => (criando = true)}><Plus size={20} /> Novo evento</button></div>
{#if eventos?.length === 0}
  <p class="fraco vazio">Crie um evento e mande o convite. As pessoas pedem as músicas pelo celular e tudo fica pronto antes da festa.</p>
{/if}
<ul>{#each eventos ?? [] as e (e.id)}
  <li><a href="/evento/{e.id}" class={{ apagado: e.estado === "encerrado" }} onclick={(x) => { x.preventDefault(); rota.ir(`/evento/${e.id}`); }}>
    <span><strong>{e.nome}</strong><span class="fraco">{dia(e.data) || "Sem data"}</span></span>
    <span class="dir"><span class={e.estado}>{SIT[e.estado]}</span><span class="fraco num">{e.pedidos} {e.pedidos === 1 ? "música" : "músicas"}, {e.convidados} {e.convidados === 1 ? "pessoa" : "pessoas"}</span></span>
  </a></li>
{/each}</ul>

{#if criando}
  <Folha titulo="Novo evento" fechar={() => (criando = false)}>
    <form onsubmit={(e) => { e.preventDefault(); criar(); }}>
      <label class="campo"><span>Nome</span><input bind:value={nome} maxlength="80" required /></label>
      <label class="campo"><span>Data (opcional)</span><input type="date" bind:value={data} /></label>
      <button class="botao forte" disabled={!nome.trim()}>Criar evento</button>
    </form>
  </Folha>
{/if}

<style>
  .topo { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 20px; }
  .vazio { max-width: 46ch; font-size: 1.125rem; padding: 24px 0; }
  li + li { border-top: 1px solid var(--linha); }
  a { display: flex; justify-content: space-between; gap: 20px; padding: 18px 0; text-decoration: none; }
  a > span { display: grid; min-width: 0; }
  strong { font: 650 1.375rem/1.25 var(--titulo); }
  .dir { text-align: right; flex: none; }
  .ao_vivo { color: var(--destaque); font-weight: 650; }
  .apagado { opacity: 0.6; }
  form { display: grid; gap: 16px; }
</style>
