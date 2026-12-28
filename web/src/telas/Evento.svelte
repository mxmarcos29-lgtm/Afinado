<script lang="ts">
  import ArrowUpToLine from "@lucide/svelte/icons/arrow-up-to-line";
  import ChevronDown from "@lucide/svelte/icons/chevron-down";
  import ChevronUp from "@lucide/svelte/icons/chevron-up";
  import Check from "@lucide/svelte/icons/check";
  import Copy from "@lucide/svelte/icons/copy";
  import Ellipsis from "@lucide/svelte/icons/ellipsis";
  import MonitorPlay from "@lucide/svelte/icons/monitor-play";
  import Pause from "@lucide/svelte/icons/pause";
  import Play from "@lucide/svelte/icons/play";
  import Plus from "@lucide/svelte/icons/plus";
  import SkipForward from "@lucide/svelte/icons/skip-forward";
  import Trash from "@lucide/svelte/icons/trash-2";
  import { onDestroy } from "svelte";
  import { flip } from "svelte/animate";
  import { fade } from "svelte/transition";
  import { api, dia, ler, tempo, virgula, type Pedido } from "../lib/api";
  import { andando, saindo } from "../lib/mover";
  import { recados, rota } from "../lib/rota.svelte";
  import { Vivo } from "../lib/vivo.svelte";
  import Confirmar from "../partes/Confirmar.svelte";
  import Esqueleto from "../partes/Esqueleto.svelte";
  import Folha from "../partes/Folha.svelte";
  import Menu from "../partes/Menu.svelte";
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
  let menu = $state(0), copiado = $state(false);
  const tirar = (p: Pedido) => recados.tentar(() => api("DELETE", `/eventos/${id}/pedidos/${p.id}`), "Retirada da fila.");
  const mudar = (v: object, ok = "") => recados.tentar(() => api("PATCH", `/eventos/${id}`, v), ok);
  const controle = (acao: string) => recados.tentar(() => api("POST", `/eventos/${id}/controle`, { acao }));
  const verPessoas = () => recados.tentar(async () => { pessoas = await ler(`/eventos/${id}/convidados`); folha = "pessoas"; });
  const bloquear = (p: (typeof pessoas)[number]) => recados.tentar(async () => {
    await api("POST", `/convidados/${p.id}/bloquear?sim=${!p.bloqueado}`);
    pessoas = await ler(`/eventos/${id}/convidados`);
  });
  async function copiar() {
    try { await navigator.clipboard.writeText(link); }
    catch {
      // Em http, dentro de casa, o navegador só deixa copiar do jeito antigo.
      const t = document.createElement("textarea");
      t.value = link;
      document.body.append(t);
      t.select();
      const deu = document.execCommand("copy");
      t.remove();
      if (!deu) { recados.dizer(`O navegador não deixou copiar. O link é ${link}`, true); return; }
    }
    copiado = true;
    setTimeout(() => (copiado = false), 2000);
  }
  async function apagar() {
    if (await recados.tentar(() => api("DELETE", `/eventos/${id}`))) rota.ir("/");
  }
  async function trocar() {
    if (await recados.tentar(() => api("POST", `/eventos/${id}/codigo`), "Código trocado.")) folha = "";
  }
</script>

{#if e}
  <div class="topo">
    <div><h1>{e.nome}</h1>{#if e.data}<p class="fraco">{dia(e.data)}</p>{/if}</div>
    <div class="botoes"><button class="botao forte" onclick={() => rota.ir(`/palco/${id}`)}><MonitorPlay size={20} /> Abrir palco</button>
      <button class="botao" onclick={() => rota.ir(`/cantar/${id}`)}><Plus size={20} /> Pedir música</button></div>
  </div>

  <div class="colunas">
    <div class="fila">
      {#if e.estado === "encerrado"}<p class="aviso">Evento encerrado <button class="botao" onclick={() => mudar({ estado: "aberto" })}>Reabrir evento</button></p>{/if}
      {#if cantando}
        <section><h2>No palco</h2><div class="palco"><LinhaMusica m={cantando.dados} quem={cantando.cantor} />
          {#if vivo.tocando}<span class="num fraco">{tempo(vivo.tocando.tempo)}</span>
            <button class="icone" title={vivo.tocando.tocando ? "Pausar" : "Tocar"} aria-label={vivo.tocando.tocando ? "Pausar" : "Tocar"} onclick={() => controle(vivo.tocando?.tocando ? "pausar" : "tocar")}>{#if vivo.tocando.tocando}<Pause />{:else}<Play />{/if}</button>
            <button class="icone" title="Próxima música" aria-label="Próxima música" onclick={() => controle("pular")}><SkipForward /></button>{/if}</div></section>
      {/if}
      {#if pendentes.length}
        <section><h2>Pedidos para aprovar</h2><ul>{#each pendentes as p (p.id)}
          <li class="palco" out:fade={saindo()} animate:flip={andando()}><LinhaMusica m={p.dados} titulo={p.titulo ?? ""} quem={p.cantor} />
            <button class="botao" onclick={() => pedido(p, { aprovar: true })}>Aprovar</button><button class="botao limpo" onclick={() => tirar(p)}>Recusar</button></li>{/each}</ul></section>
      {/if}
      <section>
        <div class="titulo"><h2>Fila</h2>{#if faltando}<span class={vivo.estado?.pc ? "fraco" : "alerta"}>{faltando} em preparo{vivo.estado?.pc ? "" : ", mas o PC está desligado"}</span>{/if}</div>
        {#if espera.length}<ul>{#each espera as p, i (p.id)}
          <li class="item" out:fade={saindo()} animate:flip={andando()}>
            <LinhaMusica m={p.dados} titulo={p.titulo ?? ""} quem={p.cantor} numero={i + 1} aberto={menu === p.id} clicar={() => (menu = menu === p.id ? 0 : p.id)}>
              {#snippet fim()}<Ellipsis size={20} />{/snippet}
            </LinhaMusica>
            {#if menu === p.id}<Menu fechar={() => (menu = 0)}>
              {#if espera.length > 1}<button disabled={i === 0} onclick={() => { menu = 0; pedido(p, { posicao: 0 }); }}><ArrowUpToLine size={20} /> Cantar em seguida</button>
              <button disabled={i === 0} onclick={() => pedido(p, { posicao: i - 1 })}><ChevronUp size={20} /> Subir</button>
              <button disabled={i === espera.length - 1} onclick={() => pedido(p, { posicao: i + 1 })}><ChevronDown size={20} /> Descer</button>{/if}
              <button class="perigo" onclick={() => { menu = 0; tirar(p); }}><Trash size={20} /> Tirar da fila</button>
            </Menu>{/if}
          </li>{/each}</ul>
        {:else}<p class="fraco">Ninguém pediu música ainda.</p>{/if}
      </section>
      {#if vivo.estado?.notas.length}<section><h2>Notas</h2><ol>{#each vivo.estado.notas as n (n.id)}<li class="nota"><span class="corta"><strong>{n.cantor}</strong> <span class="fraco">{n.titulo}</span></span><b class="num">{virgula(n.nota)}</b></li>{/each}</ol></section>{/if}
    </div>

    <aside>
      <h2>Convite</h2>
      <div class="qr"><Qr texto={link} /></div>
      <p class="codigo">{e.codigo}</p>
      {#if so}<p class="alerta">Só funciona na sua casa. Coloque o endereço público em Ajustes antes de mandar.</p>{/if}
      <button class="botao" onclick={copiar}><span class="troca"><span class={{ fora: copiado }}><Copy size={20} /></span><span class={{ fora: !copiado }}><Check size={20} /></span></span> {copiado ? "Link copiado" : "Copiar link"}</button>
      <a class="botao" href="https://wa.me/?text={encodeURIComponent(convite)}" target="_blank" rel="noreferrer">Mandar no WhatsApp</a>
      <button class="botao" onclick={verPessoas}>Ver convidados</button>
      <button class="botao" onclick={() => (folha = "ajustes")}>Mudar regras</button>
    </aside>
  </div>
{:else if vivo.estado}<p>Este evento não existe mais.</p>
{:else}<span class="osso" style:height="32px" style:width="240px" style:margin-bottom="48px"></span><Esqueleto />{/if}

{#if folha === "ajustes" && e}
  <Folha titulo="Regras do evento" fechar={() => (folha = "")}>
    <label class="campo"><span>Nome</span><input value={e.nome} maxlength="80" onchange={(x) => mudar({ nome: x.currentTarget.value }, "Salvo.")} /></label>
    <label class="campo"><span>Data</span><input type="date" value={e.data?.slice(0, 10)} onchange={(x) => x.currentTarget.value && mudar({ data: x.currentTarget.value }, "Salvo.")} /></label>
    <label class="campo"><span>Músicas por pessoa na fila</span><input type="number" min="1" max="50" value={e.max_por_pessoa} onchange={(x) => mudar({ max_por_pessoa: +x.currentTarget.value }, "Salvo.")} /></label>
    <div>
      <label class="marcar"><input type="checkbox" checked={!!e.rodizio} onchange={(x) => mudar({ rodizio: x.currentTarget.checked })} /><span>Rodízio<small>A segunda música de alguém espera a primeira de todo mundo</small></span></label>
      <label class="marcar"><input type="checkbox" checked={!!e.aprovar} onchange={(x) => mudar({ aprovar: x.currentTarget.checked })} /><span>Aprovar músicas novas</span></label>
    </div>
    <div class="botoes">
      {#if e.estado !== "encerrado"}<button class="botao" onclick={() => mudar({ estado: "encerrado" }, "Evento encerrado.")}>Encerrar evento</button>{/if}
      <Confirmar acao="Trocar código" aviso="O link antigo deixa de funcionar. Quem já entrou continua." fazer={trocar} />
      <Confirmar acao="Apagar evento" aviso="A fila e as notas somem. As músicas continuam na biblioteca." fazer={apagar} />
    </div>
  </Folha>
{:else if folha === "pessoas"}
  <Folha titulo="Convidados" fechar={() => (folha = "")}>
    {#if pessoas.length}<ul>{#each pessoas as p (p.id)}<li class="pessoa"><span class="corta">{p.nome}{#if p.bloqueado}{" "}<b class="alerta">Bloqueado</b>{/if}</span><button class="botao" onclick={() => bloquear(p)}>{p.bloqueado ? "Liberar" : "Bloquear"}</button></li>{/each}</ul>
    {:else}<p class="fraco">Ninguém entrou ainda.</p>{/if}
  </Folha>
{/if}

<style>
  .topo { display: flex; justify-content: space-between; align-items: start; gap: 16px 24px; flex-wrap: wrap; margin-bottom: 32px; }
  .botoes { display: flex; gap: 8px; flex-wrap: wrap; }
  .colunas { display: grid; grid-template-columns: minmax(0, 1fr) 280px; gap: 48px; }
  .fila { display: grid; grid-template-columns: minmax(0, 1fr); gap: 32px; align-content: start; }
  section { display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px; }
  .titulo { display: flex; align-items: baseline; justify-content: space-between; gap: 16px; }
  .palco { display: flex; align-items: center; gap: 8px; }
  .palco > :global(.linha) { flex: 1; }
  .item :global(.linha > svg) { color: var(--fraco); flex: none; }
  aside { display: grid; gap: 8px; align-content: start; }
  .codigo { font: 700 2rem/1.25 var(--titulo); letter-spacing: 0.12em; user-select: all; }
  .alerta { color: var(--erro); font-weight: 600; }
  aside .alerta { margin-bottom: 8px; }
  .aviso { display: flex; align-items: center; justify-content: space-between; gap: 16px; font-weight: 600; }
  .troca { display: grid; }
  .troca span { grid-area: 1 / 1; display: grid; transition: opacity 0.2s, filter 0.2s; }
  .troca .fora { opacity: 0; filter: blur(4px); }
  .nota, .pessoa { display: flex; justify-content: space-between; align-items: center; gap: 16px; padding: 8px 0; }
  @media (max-width: 820px) { .colunas { grid-template-columns: minmax(0, 1fr); } .qr { max-width: 280px; } }
</style>
