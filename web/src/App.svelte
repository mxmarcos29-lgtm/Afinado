<script lang="ts">
  import { Erro, ler, type Eu } from "./lib/api";
  import { recados, rota } from "./lib/rota.svelte";
  import Anfitriao from "./telas/Anfitriao.svelte";
  import Convidado from "./telas/Convidado.svelte";
  import Entrada from "./telas/Entrada.svelte";
  import Palco from "./telas/Palco.svelte";

  let eu = $state.raw<Eu | null>(null);
  let falha = $state("");
  async function ver() {
    try {
      eu = await ler<Eu>("/eu");
      falha = "";
    } catch (e) {
      falha = (e as Erro).message;
      setTimeout(ver, 3000);
    }
  }
  ver();

  // Volta para o topo a cada recado, senão ele fica escondido atrás de uma folha aberta.
  let pilha = $state<HTMLElement>();
  $effect(() => {
    if (!pilha?.showPopover) return;
    const n = recados.lista.length, aberta = pilha.matches(":popover-open");
    if (aberta && (!n || document.querySelector("dialog[open]"))) pilha.hidePopover();
    if (n && !pilha.matches(":popover-open")) pilha.showPopover();
    if (!n) recados.segura = false;
  });

  const partes = $derived(rota.caminho.split("/").filter(Boolean));
  const convite = $derived(partes[0] === "e" ? (partes[1] ?? "") : "");
  const evento = $derived(Number(partes[1]) || 0);
</script>

{#if !eu}
  <main class="espera">{#if falha}<p>{falha}</p>{/if}</main>
{:else if eu.papel === "admin" && partes[0] === "palco" && evento}
  {#key evento}<Palco {evento} />{/key}
{:else if eu.papel === "admin" && !(partes[0] === "cantar" && evento) && !convite}
  <Anfitriao {partes} sair={ver} />
{:else if eu.papel === "admin" && partes[0] === "cantar"}
  <Convidado {evento} {eu} sair={ver} />
{:else if eu.papel === "convidado" && eu.evento && !convite && partes[0] !== "anfitriao"}
  <Convidado evento={eu.evento} {eu} sair={ver} />
{:else}
  <Entrada codigo={convite} anfitriao={["anfitriao", "palco"].includes(partes[0] ?? "")} nome={eu.nome ?? ""} admin={eu.papel === "admin"} pronto={ver} />
{/if}

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class="recados" role="status" popover="manual" bind:this={pilha} onpointerenter={() => (recados.segura = true)} onpointerleave={() => (recados.segura = false)}
  onfocusin={() => (recados.segura = true)} onfocusout={() => (recados.segura = false)}>
  {#each recados.lista as r, i (r.id)}<p class={{ ruim: r.ruim }} style:--atras={recados.lista.length - 1 - i}><span>{r.texto}</span>{#if r.acao}<button onclick={() => { r.acao?.fazer(); recados.tirar(r.id); }}>{r.acao.nome}</button>{/if}</p>{/each}
</div>

<style>
  .espera { min-height: 100dvh; display: grid; place-items: center; padding: 24px; color: var(--fraco); }
  .recados { position: fixed; z-index: 100; inset: auto 0 calc(var(--base, 8px) + 16px); width: fit-content; max-width: calc(100% - 32px); margin: 0 auto; padding: 0; border: 0; background: none; overflow: visible; }
  .recados:popover-open, .recados:not([popover]) { display: grid; justify-items: center; }
  p { grid-area: 1 / 1; align-self: end; max-width: 480px; min-height: 48px; padding: 8px 16px; border-radius: var(--r-g); background: var(--aviso); color: var(--creme); display: flex; align-items: center; gap: 8px; font-weight: 600; box-shadow: 0 8px 24px #07080f40; animation: entra 0.25s var(--sai);
    translate: 0 calc(var(--atras) * -8px); scale: calc(1 - var(--atras) * 0.04); transition: translate 0.2s var(--sai), scale 0.2s var(--sai); }
  .ruim { background: #a3201a; color: #fff; }
  .recados:is(:hover, :focus-within) p { grid-area: auto; translate: 0; scale: 1; margin-top: 8px; }
  button { min-height: 44px; margin: -4px -12px -4px 0; padding: 0 12px; color: var(--laranja); font-weight: 700; }
</style>
