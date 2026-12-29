<script lang="ts">
  import { onDestroy } from "svelte";
  import { api, ler } from "../lib/api";
  import { copiarTexto } from "../lib/copiar";
  import { recados } from "../lib/rota.svelte";

  import Esqueleto from "../partes/Esqueleto.svelte";

  let { sair }: { sair: () => void } = $props();
  interface Sistema { versao: string; chave_pc: string; livre: number; total: number; baixar_video: boolean; endereco: string; daqui: string; esperando: number; pcs: { nome: string; gpu: string; ligado: boolean }[] }
  let s = $state.raw<Sistema | null>(null), copiado = $state(false);
  const ver = async () => { s = await ler("/sistema"); };
  recados.tentar(ver);
  const t = setInterval(() => ver().catch(() => {}), 5000);
  onDestroy(() => clearInterval(t));
  const mudar = (v: object) => recados.tentar(async () => { await api("PATCH", "/sistema", v); await ver(); }, "Salvo.");
  async function copiar() {
    const dados = `${s!.daqui}#${s!.chave_pc}`;
    if (!(await copiarTexto(dados))) return recados.dizer(`O navegador não deixou copiar. Os dados são ${dados}`, true);
    copiado = true;
    setTimeout(() => (copiado = false), 2000);
  }
  const gb = (n: number) => (n / 1024 ** 3).toLocaleString("pt-BR", { maximumFractionDigits: 0 });
</script>

<h1>Ajustes</h1>
{#if s}
  <section>
    <h2>PC de processamento</h2>
    {#each s.pcs as p (p.nome)}<p><strong>{p.nome}</strong> <span class="fraco">{p.gpu}</span>{#if !p.ligado}{" "}<b>Desligado</b>{/if}</p>
    {:else}<p>Nenhum PC conectado. Sem ele, a música toca com a voz original e sem nota.</p>{/each}
    {#if s.esperando}<p class="fraco num">{s.esperando} {s.esperando === 1 ? "música esperando" : "músicas esperando"}</p>{/if}
    <div class="lado">
      <a class={["botao", { forte: !s.pcs.length }]} href="/api/sistema/cantoria-pc.zip" download>Baixar programa do Windows</a>
      <button class="botao" onclick={copiar}>{copiado ? "Dados copiados" : "Copiar dados de conexão"}</button>
    </div>
    {#if !s.pcs.length}<p class="fraco pequeno">Extraia o ZIP e abra o Cantoria.bat. Ele já vem conectado a este NAS.</p>{/if}
  </section>
  <section>
    <h2>Notebook para a festa</h2>
    <p>Um programa só para o palco, para ligar o notebook na TV de outra casa.</p>
    <a class="botao" href="/api/sistema/cantoria-notebook.zip" download>Baixar programa do notebook</a>
    <p class="fraco pequeno">No notebook, extraia o ZIP e abra o Cantoria.bat.</p>
    {#if !s.endereco.startsWith("https:")}<p class="fraco pequeno">Fora da sua rede, ele precisa do endereço público, logo abaixo.</p>{/if}
  </section>
  <section>
    <h2>Acesso de fora de casa</h2>
    <label class="campo"><span>Endereço público</span><input value={s.endereco} placeholder="https://karaoke.seudominio.com" inputmode="url" onchange={(e) => mudar({ endereco: e.currentTarget.value })} /></label>
    <p class="fraco pequeno">Sem https, o celular não funciona como microfone.</p>
  </section>
  <section>
    <h2>Armazenamento</h2>
    <p class="num">{gb(s.livre)} GB livres de {gb(s.total)} GB</p>
    <label class="marcar"><input type="checkbox" checked={s.baixar_video} onchange={(e) => mudar({ baixar_video: e.currentTarget.checked })} /><span>Baixar o vídeo para o fundo do palco<small>De 20 a 80 MB por música</small></span></label>
  </section>
  <button class="botao" onclick={sair}>Sair deste aparelho</button>
{:else}<Esqueleto linhas={4} capa={false} />{/if}

<style>
  h1 { margin-bottom: 24px; }
  section { display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px; max-width: 620px; margin-bottom: 48px; }
  .lado { display: flex; flex-wrap: wrap; gap: 8px; }
  b { color: var(--erro); }
  .botao { justify-self: start; }
</style>
