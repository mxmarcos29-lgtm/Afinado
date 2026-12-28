<script lang="ts">
  import { api, dia, ler, type Evento } from "../lib/api";
  import { CARTAZ } from "../lib/cores";
  import { rota } from "../lib/rota.svelte";
  import Grao from "../partes/Grao.svelte";

  let { codigo, anfitriao, nome: inicial, admin, pronto }: {
    codigo: string; anfitriao: boolean; nome: string; admin: boolean; pronto: () => Promise<void>;
  } = $props();
  // svelte-ignore state_referenced_locally
  let digitado = $state(codigo), nome = $state(admin ? "" : inicial), senha = $state("");
  let evento = $state.raw<Pick<Evento, "id" | "nome" | "data" | "estado"> | null>(null);
  let erro = $state(""), indo = $state(false);

  async function fazer(f: () => Promise<void>) {
    erro = "";
    indo = true;
    try { await f(); } catch (e) { erro = (e as Error).message; }
    indo = false;
  }
  const procurar = () => fazer(async () => {
    const c = digitado.trim().toUpperCase();
    evento = await ler(`/convite/${encodeURIComponent(c)}`);
    if (admin && evento) { rota.ir(`/cantar/${evento.id}`, true); return; }
    rota.ir(`/e/${c}`, true);
  });
  const entrar = () => fazer(async () => {
    await api("POST", `/convite/${encodeURIComponent(digitado.trim())}`, { nome });
    await pronto();
    rota.ir("/", true);
  });
  const logar = () => fazer(async () => {
    await api("POST", "/admin/entrar", { senha });
    await pronto();
    if (!rota.caminho.startsWith("/palco")) rota.ir("/", true);
  });
  // svelte-ignore state_referenced_locally
  if (codigo) procurar();
</script>

<div class="fundo"><Grao forma="arco" paradas={CARTAZ} cx={1.25} cy={1.2} raio={0.72} /></div>
<main>
  <p class="marca"><img src="/icone.svg" alt="" width="36" height="36" /> Cantoria</p>
  {#if anfitriao}
    <h1>Entrar como anfitrião</h1>
    <form onsubmit={(e) => { e.preventDefault(); logar(); }}>
      <label class="campo"><span>Senha</span><input type="password" bind:value={senha} autocomplete="current-password" required /></label>
      {#if erro}<p class="erro" role="alert">{erro}</p>{/if}
      <button class="botao forte" disabled={indo}>Entrar</button>
    </form>
    <button class="botao limpo" onclick={() => rota.ir("/")}>Tenho um código de evento</button>
  {:else if evento}
    <div>
      <h1>{evento.nome}</h1>
      {#if evento.data}<p class="fraco quando">{dia(evento.data)}</p>{/if}
    </div>
    <form onsubmit={(e) => { e.preventDefault(); entrar(); }}>
      <label class="campo"><span>Seu nome, como vai aparecer no palco</span>
        <input bind:value={nome} maxlength="40" autocomplete="given-name" required /></label>
      {#if erro}<p class="erro" role="alert">{erro}</p>{/if}
      <button class="botao forte" disabled={indo || !nome.trim()}>Escolher músicas</button>
    </form>
  {:else}
    <h1>Escolha o que vai cantar antes de a festa começar</h1>
    <form onsubmit={(e) => { e.preventDefault(); procurar(); }}>
      <label class="campo"><span>Código do evento</span>
        <input class="codigo" bind:value={digitado} oninput={() => { if (digitado.trim().length === 6 && !indo) procurar(); }} maxlength="6" autocapitalize="characters" autocomplete="off" spellcheck="false" required /></label>
      {#if erro}<p class="erro" role="alert">{erro}</p>{/if}
      <button class="botao forte" disabled={indo}>Continuar</button>
    </form>
    <button class="botao limpo" onclick={() => rota.ir("/anfitriao")}>Sou o anfitrião</button>
  {/if}
</main>

<style>
  main { min-height: 100dvh; max-width: 440px; margin: 0 auto; padding: 32px 24px calc(32px + env(safe-area-inset-bottom)); display: flex; flex-direction: column; gap: 28px; position: relative; }
  .marca { display: flex; align-items: center; gap: 10px; font: 650 1.25rem var(--titulo); }
  .fundo { position: fixed; inset: 0; }
  h1 { font-size: clamp(2.75rem, 13vw, 3.75rem); margin-top: 3vh; }
  input:not(:focus) { background: #fffaf2; }
  .quando { margin-top: 10px; font-size: 1.125rem; }
  form { display: grid; gap: 16px; }
  .codigo { font: 700 1.75rem var(--titulo); letter-spacing: 0.18em; text-transform: uppercase; min-height: 64px; }
  .erro { color: var(--erro); }
  .limpo { align-self: start; background: var(--creme); }
  .campo > span { color: var(--texto); }
</style>
