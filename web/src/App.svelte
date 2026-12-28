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

<div class="recados" role="status">
  {#each recados.lista as r (r.id)}<p class={{ ruim: r.ruim }}><span>{r.texto}</span>{#if r.acao}<button onclick={() => { r.acao?.fazer(); recados.tirar(r.id); }}>{r.acao.nome}</button>{/if}</p>{/each}
</div>

<style>
  .espera { min-height: 100dvh; display: grid; place-items: center; padding: 24px; color: var(--fraco); }
  .recados { position: fixed; z-index: 100; inset: auto 16px calc(140px + env(safe-area-inset-bottom)); display: grid; gap: 8px; justify-items: center; pointer-events: none; }
  .recados p { max-width: 480px; padding: 12px 18px; border-radius: 16px; background: var(--tinta); color: var(--creme); display: flex; align-items: center; gap: 4px; font-weight: 600; box-shadow: 0 8px 32px #07080f40; animation: entra 0.25s var(--sai); }
  .recados .ruim { background: #a3201a; color: #fff; }
  .recados button { pointer-events: auto; min-height: 44px; margin: -10px -12px -10px 0; padding: 0 14px; color: var(--laranja); font-weight: 700; }
</style>
