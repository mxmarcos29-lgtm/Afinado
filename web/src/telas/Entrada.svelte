<script lang="ts">
  import { onMount } from "svelte";
  import { api, dia, ler, type Evento } from "../lib/api";
  import { FAIXAS, TINTA } from "../lib/cores";
  import { rota } from "../lib/rota.svelte";
  import Pontos from "../partes/Pontos.svelte";

  let { codigo, anfitriao, nome: inicial, admin, pronto }: {
    codigo: string; anfitriao: boolean; nome: string; admin: boolean; pronto: () => Promise<void>;
  } = $props();
  // svelte-ignore state_referenced_locally
  let digitado = $state(codigo), nome = $state(admin ? "" : inicial), senha = $state("");
  let evento = $state.raw<Pick<Evento, "id" | "nome" | "data" | "estado"> | null>(null);
  let texto = $state<HTMLElement>();
  let erro = $state(""), indo = $state(false);
  // A capa é sempre escura, para o texto ficar na parte escura do desenho. A barra do celular acompanha.
  onMount(() => {
    const m = document.querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]'), antes = [...m].map((x) => x.content);
    m.forEach((x) => (x.content = TINTA));
    return () => m.forEach((x, i) => (x.content = antes[i]!));
  });
  const limpar = () => (erro = "");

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

{#snippet aviso()}<p class="erro" id="erro" role="alert">{erro}</p>{/snippet}

<div class="noite">
<div class="fundo"><Pontos forma="capa" paradas={FAIXAS} onda={0.05} livre={texto} /></div>
<main><div class="texto" bind:this={texto}>
  <p class="marca"><img src="/marca.svg" alt="" width="31" height="24" /> Cantoria</p>
  {#if anfitriao}
    <form onsubmit={(e) => { e.preventDefault(); logar(); }}>
      <h1><label for="senha">Senha do anfitrião</label></h1>
      <input id="senha" type="password" bind:value={senha} oninput={limpar} autocomplete="current-password" required aria-invalid={!!erro} aria-describedby="erro" />
      {@render aviso()}
      <button class="botao forte" disabled={indo}>Entrar</button>
    </form>
    <button class="botao outra" onclick={() => rota.ir("/")}>Usar código do evento</button>
  {:else if evento}
    <form onsubmit={(e) => { e.preventDefault(); entrar(); }}>
      <h1>{evento.nome}</h1>
      <p class="quando">{dia(evento.data)}</p>
      <label class="campo"><span>Seu nome</span>
        <input bind:value={nome} oninput={limpar} maxlength="40" autocomplete="given-name" required aria-invalid={!!erro} aria-describedby="erro" /></label>
      {@render aviso()}
      <button class="botao forte" disabled={indo || !nome.trim()}>Entrar no evento</button>
    </form>
  {:else if codigo && indo}
    <div class="ossos" role="status"><span class="so-leitor">Carregando</span><span class="osso" style:height="3.5rem"></span><span class="osso" style:height="48px"></span><span class="osso" style:height="44px"></span></div>
  {:else}
    <form onsubmit={(e) => { e.preventDefault(); procurar(); }}>
      <h1><label for="codigo">Código do evento</label></h1>
      <input id="codigo" class="codigo" bind:value={digitado} oninput={() => { limpar(); if (digitado.trim().length === 6 && !indo) procurar(); }} maxlength="6" autocapitalize="characters" autocomplete="off" spellcheck="false" required aria-invalid={!!erro} aria-describedby="erro" />
      {@render aviso()}
      <button class="botao forte" disabled={indo}>Abrir evento</button>
    </form>
    <button class="botao outra" onclick={() => rota.ir("/anfitriao")}>Entrar como anfitrião</button>
  {/if}
</div></main>
</div>

<style>
  main { min-height: 100dvh; max-width: 440px; margin: 0 auto; padding: 32px var(--margem) calc(32px + env(safe-area-inset-bottom)); position: relative; }
  .texto { display: flex; flex-direction: column; gap: 32px; }
  /* Com espaço sobrando, o texto fica à esquerda, na parte escura. */
  @media (min-width: 800px) { main { margin-left: clamp(32px, 8vw, 160px); } }
  .marca { display: flex; align-items: center; gap: 8px; min-height: 32px; font: 650 1.125rem var(--titulo); }
  .fundo { position: fixed; inset: 0; background: var(--tinta); }
  h1 { font-size: clamp(2.5rem, 12vw, 3.5rem); margin-bottom: 8px; overflow-wrap: anywhere; }
  form, .ossos { display: grid; gap: 8px; }
  .ossos { gap: 24px; }
  input { background: var(--alto); border-color: var(--linha); }
  input[aria-invalid="true"] { border-color: var(--erro); animation: nao 0.35s; }
  @keyframes nao { 20%, 60% { translate: -6px; } 40%, 80% { translate: 6px; } }
  .codigo { font: 700 1.75rem var(--titulo); letter-spacing: 0.18em; text-transform: uppercase; min-height: 64px; }
  /* O lugar do erro já existe: quando ele chega, o botão não desce. */
  .erro { color: var(--erro); font-weight: 600; min-height: 24px; }
  .quando { margin-bottom: 24px; }
  .campo > span { color: var(--texto); }
  .outra { align-self: start; background: var(--alto); }
</style>
