<script lang="ts">
  import ArrowUpToLine from "@lucide/svelte/icons/arrow-up-to-line";
  import ChevronDown from "@lucide/svelte/icons/chevron-down";
  import ChevronUp from "@lucide/svelte/icons/chevron-up";
  import Copy from "@lucide/svelte/icons/copy";
  import MonitorPlay from "@lucide/svelte/icons/monitor-play";
  import Pause from "@lucide/svelte/icons/pause";
  import Play from "@lucide/svelte/icons/play";
  import Plus from "@lucide/svelte/icons/plus";
  import SkipForward from "@lucide/svelte/icons/skip-forward";
  import Trash from "@lucide/svelte/icons/trash-2";
  import { onDestroy } from "svelte";
  import { api, dia, ler, tempo, virgula, type Pedido } from "../lib/api";
  import { recados, rota } from "../lib/rota.svelte";
  import { Vivo } from "../lib/vivo.svelte";
  import Folha from "../partes/Folha.svelte";
  import LinhaMusica from "../partes/Musica.svelte";
  import Qr from "../partes/Qr.svelte";

  let { id }: { id: number } = $props();
  // svelte-ignore state_referenced_locally
  const vivo = new Vivo(id);
  onDestroy(() => vivo.fechar());
  const e = $derived(vivo.estado?.evento ?? null);
  const fila = $derived(vivo.estado?.fila ?? []);
  const espera = $derived(fila.filter((p) => p.estado === "espera"));
  const pendentes = $derived(fila.filter((p) => p.estado === "pendente"));
  const cantando = $derived(fila.find((p) => p.estado === "cantando"));
  const faltando = $derived(espera.filter((p) => p.dados && !["pronta", "erro"].includes(p.dados.estado)).length);

  let endereco = $state("");
  ler<{ endereco: string }>("/endereco").then((r) => (endereco = r.endereco || location.origin)).catch(() => (endereco = location.origin));
  const link = $derived(e ? `${endereco}/e/${e.codigo}` : "");
  const convite = $derived(e ? `${e.nome}${e.data ? `, ${dia(e.data)}` : ""}. Escolha o que você vai cantar: ${link}` : "");
  const so = $derived(/^https?:\/\/(localhost|127\.|192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\.|[^/.]+(:|$)|[^/]+\.local)/.test(endereco));

  let folha = $state<"" | "ajustes" | "pessoas">("");
  let pessoas = $state.raw<{ id: number; nome: string; bloqueado: number }[]>([]);
  const pedido = (p: Pedido, v: object) => recados.tentar(() => api("PATCH", `/eventos/${id}/pedidos/${p.id}`, v));
  const tirar = (p: Pedido) => recados.tentar(() => api("DELETE", `/eventos/${id}/pedidos/${p.id}`), "Retirada da fila.");
  const mudar = (v: object, ok = "") => recados.tentar(() => api("PATCH", `/eventos/${id}`, v), ok);
  const controle = (acao: string) => recados.tentar(() => api("POST", `/eventos/${id}/controle`, { acao }));
  const verPessoas = () => recados.tentar(async () => { pessoas = await ler(`/eventos/${id}/convidados`); folha = "pessoas"; });
  const bloquear = (p: (typeof pessoas)[number]) => recados.tentar(async () => {
    await api("POST", `/convidados/${p.id}/bloquear?sim=${!p.bloqueado}`);
    pessoas = await ler(`/eventos/${id}/convidados`);
  });
  async function copiar() {
    try { await navigator.clipboard.writeText(link); recados.dizer("Link copiado."); }
    catch { recados.dizer("O navegador não deixou copiar. Selecione o link na tela.", true); }
  }
  async function apagar() {
    if (confirm(`Apagar "${e?.nome}", com a fila e as notas? As músicas continuam na biblioteca.`) && await recados.tentar(() => api("DELETE", `/eventos/${id}`))) rota.ir("/");
  }
  async function trocar() {
    if (confirm("Trocar o código? O link antigo deixa de funcionar. Quem já entrou continua.")) await recados.tentar(() => api("POST", `/eventos/${id}/codigo`), "Código novo criado.");
  }
</script>

{#if e}
  <div class="topo">
    <div><h1>{e.nome}</h1><p class="fraco">{dia(e.data)}</p></div>
    <div class="botoes"><button class="botao forte" onclick={() => rota.ir(`/palco/${id}`)}><MonitorPlay size={20} /> Abrir o palco</button>
      <button class="botao" onclick={() => rota.ir(`/cantar/${id}`)}><Plus size={20} /> Pedir música</button></div>
  </div>

  <div class="colunas">
    <div class="fila">
      {#if e.estado === "encerrado"}<p class="aviso">Evento encerrado: ninguém pode pedir músicas. <button class="botao limpo" onclick={() => mudar({ estado: "aberto" })}>Reabrir</button></p>{/if}
      {#if cantando}
        <section><h2>No palco</h2><ul><LinhaMusica m={cantando.dados} quem={cantando.cantor}>
          {#snippet acoes()}{#if vivo.tocando}<span class="num pequeno fraco">{tempo(vivo.tocando.tempo)}</span>
            <button class="icone" aria-label={vivo.tocando.tocando ? "Pausar" : "Tocar"} onclick={() => controle(vivo.tocando?.tocando ? "pausar" : "tocar")}>{#if vivo.tocando.tocando}<Pause />{:else}<Play />{/if}</button>
            <button class="icone" aria-label="Próxima" onclick={() => controle("pular")}><SkipForward /></button>{/if}{/snippet}
        </LinhaMusica></ul></section>
      {/if}
      {#if pendentes.length}
        <section><h2>Esperando sua aprovação</h2><ul>{#each pendentes as p (p.id)}
          <LinhaMusica m={p.dados} titulo={p.titulo ?? ""} quem={p.cantor}>
            {#snippet acoes()}<button class="botao forte" onclick={() => pedido(p, { aprovar: true })}>Aprovar</button><button class="icone" aria-label="Recusar" onclick={() => tirar(p)}><Trash size={20} /></button>{/snippet}
          </LinhaMusica>{/each}</ul></section>
      {/if}
      <section>
        <h2>Fila</h2>
        {#if faltando}<p class="fraco pequeno">{faltando === 1 ? "Uma música ainda está sendo preparada." : `${faltando} músicas ainda estão sendo preparadas.`}{#if !vivo.estado?.pc}{" "}<span class="alerta">O PC está desligado; elas esperam por ele.</span>{/if}</p>{/if}
        {#if espera.length}<ul>{#each espera as p, i (p.id)}
          <LinhaMusica m={p.dados} titulo={p.titulo ?? ""} quem={p.cantor} numero={i + 1} mostrarPronta>
            {#snippet acoes()}
              <button class="icone larga" aria-label="Cantar em seguida" disabled={i === 0} onclick={() => pedido(p, { posicao: 0 })}><ArrowUpToLine size={20} /></button>
              <button class="icone" aria-label="Subir" disabled={i === 0} onclick={() => pedido(p, { posicao: i - 1 })}><ChevronUp /></button>
              <button class="icone larga" aria-label="Descer" disabled={i === espera.length - 1} onclick={() => pedido(p, { posicao: i + 1 })}><ChevronDown /></button>
              <button class="icone" aria-label="Tirar da fila" onclick={() => tirar(p)}><Trash size={20} /></button>
            {/snippet}
          </LinhaMusica>{/each}</ul>
        {:else}<p class="fraco">Ninguém pediu música ainda. Mande o convite.</p>{/if}
      </section>
      {#if vivo.estado?.notas.length}<section><h2>Notas</h2><ol>{#each vivo.estado.notas as n (n.id)}<li class="nota"><span class="corta"><strong>{n.cantor}</strong> <span class="fraco">{n.titulo}</span></span><b class="num">{virgula(n.nota)}</b></li>{/each}</ol></section>{/if}
    </div>

    <aside>
      <h2>Convite</h2>
      <div class="qr"><Qr texto={link} /></div>
      <p class="codigo">{e.codigo}</p>
      <p class="link pequeno fraco">{link}</p>
      {#if so}<p class="pequeno alerta">Este endereço só funciona na sua casa. Configure o acesso externo em Ajustes antes de mandar o convite.</p>{/if}
      <div class="botoes"><button class="botao" onclick={copiar}><Copy size={18} /> Copiar link</button>
        <a class="botao" href="https://wa.me/?text={encodeURIComponent(convite)}" target="_blank" rel="noreferrer">Mandar no WhatsApp</a></div>
      <div class="botoes"><button class="botao limpo" onclick={verPessoas}>Quem entrou</button><button class="botao limpo" onclick={() => (folha = "ajustes")}>Regras do evento</button></div>
    </aside>
  </div>
{:else if vivo.estado}<p>Este evento não existe mais.</p>{/if}

{#if folha === "ajustes" && e}
  <Folha titulo="Regras do evento" fechar={() => (folha = "")}>
    <label class="campo"><span>Nome</span><input value={e.nome} maxlength="80" onchange={(x) => mudar({ nome: x.currentTarget.value }, "Salvo.")} /></label>
    <label class="campo"><span>Data</span><input type="date" value={e.data?.slice(0, 10)} onchange={(x) => x.currentTarget.value && mudar({ data: x.currentTarget.value }, "Salvo.")} /></label>
    <label class="campo"><span>Músicas por pessoa na fila</span><input type="number" min="1" max="50" value={e.max_por_pessoa} onchange={(x) => mudar({ max_por_pessoa: +x.currentTarget.value }, "Salvo.")} /></label>
    <div>
      <label class="marcar"><input type="checkbox" checked={!!e.rodizio} onchange={(x) => mudar({ rodizio: x.currentTarget.checked })} /><span>Rodízio<small>A segunda música de alguém espera a primeira de todo mundo.</small></span></label>
      <label class="marcar"><input type="checkbox" checked={!!e.aprovar} onchange={(x) => mudar({ aprovar: x.currentTarget.checked })} /><span>Aprovar músicas novas<small>As que já estão na biblioteca entram direto.</small></span></label>
    </div>
    <div class="botoes">
      <button class="botao" onclick={trocar}>Trocar o código</button>
      {#if e.estado !== "encerrado"}<button class="botao" onclick={() => mudar({ estado: "encerrado" }, "Evento encerrado.")}>Encerrar</button>{/if}
      <button class="botao perigo" onclick={apagar}>Apagar evento</button>
    </div>
  </Folha>
{:else if folha === "pessoas"}
  <Folha titulo="Quem entrou" fechar={() => (folha = "")}>
    {#if pessoas.length}<ul>{#each pessoas as p (p.id)}<li class="pessoa"><span class={["corta", { fraco: p.bloqueado }]}>{p.nome}</span><button class="botao limpo" onclick={() => bloquear(p)}>{p.bloqueado ? "Liberar" : "Bloquear"}</button></li>{/each}</ul>
    {:else}<p class="fraco">Ninguém abriu o convite ainda.</p>{/if}
  </Folha>
{/if}

<style>
  .topo { display: flex; justify-content: space-between; align-items: start; gap: 16px 24px; flex-wrap: wrap; margin-bottom: 28px; }
  .botoes { display: flex; gap: 8px; flex-wrap: wrap; }
  .colunas { display: grid; grid-template-columns: minmax(0, 1fr) 280px; gap: 56px; }
  .fila { display: grid; grid-template-columns: minmax(0, 1fr); gap: 32px; align-content: start; }
  section { display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px; }
  aside { display: grid; gap: 12px; align-content: start; }
  aside .botao:not(.limpo) { flex: 1; }
  .qr { max-width: 220px; }
  .codigo { font: 800 2rem var(--titulo); letter-spacing: 0.12em; }
  .link { overflow-wrap: anywhere; user-select: all; }
  .alerta { color: var(--manga); }
  .aviso { padding: 8px 16px; background: var(--mais); border-radius: 14px; }
  .nota, .pessoa { display: flex; justify-content: space-between; align-items: center; gap: 16px; padding: 6px 0; }
  @media (max-width: 820px) { .colunas { grid-template-columns: minmax(0, 1fr); gap: 40px; } .larga { display: none; } }
</style>
