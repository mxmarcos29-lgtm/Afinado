<script lang="ts">
  import { onDestroy } from "svelte";
  import { api, ler } from "../lib/api";
  import { recados } from "../lib/rota.svelte";

  let { sair }: { sair: () => void } = $props();
  interface Sistema { versao: string; chave_pc: string; livre: number; total: number; baixar_video: boolean; endereco: string; esperando: number; pcs: { nome: string; gpu: string; ligado: boolean }[] }
  let s = $state.raw<Sistema | null>(null), mostrar = $state(false);
  const ver = async () => { s = await ler("/sistema"); };
  recados.tentar(ver);
  const t = setInterval(() => ver().catch(() => {}), 5000);
  onDestroy(() => clearInterval(t));
  const mudar = (v: object) => recados.tentar(async () => { await api("PATCH", "/sistema", v); await ver(); }, "Salvo.");
  const gb = (n: number) => (n / 1024 ** 3).toLocaleString("pt-BR", { maximumFractionDigits: 0 });
</script>

<h1>Ajustes</h1>
{#if s}
  <section>
    <h2>PC de processamento</h2>
    {#each s.pcs as p (p.nome)}<p><strong>{p.nome}</strong> <span class="fraco">usando {p.gpu}</span> <span class={p.ligado ? "ok" : "off"}>{p.ligado ? "ligado" : "desligado"}</span></p>
    {:else}<p class="fraco">Nenhum PC conectado. Sem ele as músicas tocam com a voz original e sem nota.</p>{/each}
    {#if s.esperando}<p class="num">{s.esperando} {s.esperando === 1 ? "música esperando" : "músicas esperando"}.</p>{/if}
    <p class="fraco">No PC, abra o programa da Cantoria e informe estes dados:</p>
    <dl><dt class="fraco">Endereço</dt><dd>{location.origin}</dd><dt class="fraco">Chave</dt><dd>{#if mostrar}<code>{s.chave_pc}</code>{:else}<button class="botao" onclick={() => (mostrar = true)}>Mostrar a chave</button>{/if}</dd></dl>
  </section>
  <section>
    <h2>Acesso de fora de casa</h2>
    <label class="campo"><span>Endereço público, usado nos convites e no QR code</span><input value={s.endereco} placeholder="https://karaoke.seudominio.com" inputmode="url" onchange={(e) => mudar({ endereco: e.currentTarget.value })} /></label>
    <p class="fraco pequeno">O guia de instalação mostra como criar esse endereço com o Cloudflare Tunnel, sem VPN e sem abrir portas no roteador.</p>
  </section>
  <section>
    <h2>Armazenamento</h2>
    <p class="num">{gb(s.livre)} GB livres de {gb(s.total)} GB.</p>
    <label class="marcar"><input type="checkbox" checked={s.baixar_video} onchange={(e) => mudar({ baixar_video: e.currentTarget.checked })} /><span>Baixar o vídeo para o fundo do palco<small>Ocupa de 20 a 80 MB a mais por música.</small></span></label>
  </section>
  <section><button class="botao" onclick={sair}>Sair deste aparelho</button><p class="fraco pequeno">Cantoria {s.versao}</p></section>
{/if}

<style>
  h1 { margin-bottom: 28px; }
  section { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; max-width: 620px; margin-bottom: 48px; }
  dl { display: grid; grid-template-columns: auto 1fr; gap: 10px 20px; align-items: center; }
  dd { margin: 0; overflow-wrap: anywhere; user-select: all; }
  code { font-size: 1rem; }
  .ok { color: var(--destaque); }
  .off { color: var(--erro); }
  .botao { justify-self: start; }
</style>
