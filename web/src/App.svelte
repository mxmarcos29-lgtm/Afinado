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
  {#each recados.lista as r (r.id)}<p class={{ ruim: r.ruim }}>{r.texto}</p>{/each}
</div>

<style>
  .espera { min-height: 100dvh; display: grid; place-items: center; padding: 24px; color: var(--fraco); }
  .recados { position: fixed; z-index: 100; inset: auto 16px calc(140px + env(safe-area-inset-bottom)); display: grid; gap: 8px; justify-items: center; pointer-events: none; }
  .recados p { max-width: 480px; padding: 12px 18px; border-radius: 16px; background: #fff; color: #14161a; font-weight: 600; box-shadow: 0 8px 32px #0008; animation: entra 0.25s var(--sai); }
  .recados .ruim { background: #5b1a12; color: #fff; }
</style>
