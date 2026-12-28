<script lang="ts">
  import type { NotaMusical } from "../lib/api";
  import { distancia } from "../lib/nota";

  /** Guia de afinação: as notas passam e o canto acende por cima. */
  let { notas }: { notas: NotaMusical[] } = $props();
  let tela: HTMLCanvasElement;
  const JANELA = 6, PASSADO = 0.28;
  type Ponto = { t: number; y: number; bom: number };
  let rastro: Ponto[] = [];
  let centro = 60;
  $effect(() => { void notas; rastro = []; });

  export function limpar() { rastro = []; }
  /** tVoz: tempo da música em que se cantou; voz: midi já sem a mudança de tom; valor: 0 a 1 */
  export function cantar(tVoz: number, voz: number, nota: NotaMusical | null, valor: number) {
    if (Number.isNaN(voz)) return;
    const perto = nota ?? notas.find((n) => n[1] > tVoz);
    if (perto) rastro.push({ t: tVoz, y: perto[2] + distancia(voz, perto[2]), bom: nota ? valor : -1 });
  }
  /** t: tempo da música; tVoz: até onde a voz já chegou */
  export function passo(t: number, tVoz: number) {
    const c = tela?.getContext("2d");
    if (!c) return;
    const px = devicePixelRatio, w = tela.clientWidth, h = tela.clientHeight;
    if (tela.width !== Math.round(w * px)) { tela.width = Math.round(w * px); tela.height = Math.round(h * px); }
    c.setTransform(px, 0, 0, px, 0, 0);
    c.clearRect(0, 0, w, h);
    const ini = t - JANELA * PASSADO, x = (s: number) => ((s - ini) / JANELA) * w;
    const vis = notas.filter((n) => n[1] > ini && n[0] < ini + JANELA);
    rastro = rastro.filter((p) => p.t > ini - 0.2);
    if (vis.length) {
      const alvo = (Math.min(...vis.map((n) => n[2])) + Math.max(...vis.map((n) => n[2]))) / 2;
      centro += (alvo - centro) * 0.06;
    }
    const passoY = h / 17, y = (m: number) => h / 2 - (m - centro) * passoY, g = Math.max(5, h / 26);
    c.lineCap = "round";
    for (const n of vis) {
      const agora = n[0] <= t && n[1] > t;
      c.strokeStyle = agora ? "#fff0dc" : n[1] <= t ? "#fff0dc55" : "#fff0dcb0";
      c.lineWidth = g;
      c.beginPath();
      c.moveTo(x(n[0]) + g / 2, y(n[2]));
      c.lineTo(Math.max(x(n[0]) + g / 2 + 0.1, x(n[1]) - g / 2), y(n[2]));
      c.stroke();
    }
    c.lineWidth = g * 0.9;
    for (let k = 1; k < rastro.length; k++) {
      const a = rastro[k - 1]!, b = rastro[k]!;
      if (b.t - a.t > 0.13 || Math.abs(a.y - b.y) > 3) continue;
      c.strokeStyle = b.bom < 0 ? "#fff0dc66" : b.bom > 0.5 ? "#ff8f2b" : "#e8382c";
      c.beginPath();
      c.moveTo(x(a.t), y(a.y));
      c.lineTo(x(b.t), y(b.y));
      c.stroke();
    }
    const u = rastro.at(-1);
    if (u && tVoz - u.t < 0.12) {
      c.fillStyle = u.bom > 0.5 ? "#ff8f2b" : "#fff0dc";
      c.beginPath();
      c.arc(x(u.t), y(u.y), g * 1.15, 0, 7);
      c.fill();
    }
  }
</script>

<canvas bind:this={tela} aria-hidden="true"></canvas>

<style>
  canvas { display: block; width: 100%; height: 100%; mask: linear-gradient(90deg, transparent, #000 6% 90%, transparent); filter: drop-shadow(0 1px 3px #000a); }
</style>
