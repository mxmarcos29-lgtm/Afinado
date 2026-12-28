<script lang="ts">
  type Parada = [pos: number, cor: string | null];
  /**
   * Degradê granulado: em vez de misturar as cores, cada ponto sorteia um lugar perto do seu, e a borda vira areia.
   * "arco": 0 na beirada do círculo e 1 no centro. "linha": 0 em cima e 1 embaixo. Cor nula é transparente.
   */
  let { forma = "linha", paradas, ruido = 0.05, cx = 1, cy = 1, raio = 1, curva = 0, ponto = 1 }: {
    forma?: "arco" | "linha"; paradas: Parada[]; ruido?: number; cx?: number; cy?: number; raio?: number; curva?: number; ponto?: number;
  } = $props();
  let tela: HTMLCanvasElement;

  function tabela(): Uint8ClampedArray {
    const t = new Uint8ClampedArray(1024);
    const rgb = (c: string) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
    for (let i = 0; i < 256; i++) {
      const p = i / 255;
      let k = paradas.findIndex(([x]) => x >= p);
      if (k < 0) k = paradas.length - 1;
      const [pb, cb] = paradas[k]!, [pa, ca] = paradas[Math.max(0, k - 1)]!;
      const m = pb > pa ? Math.min(1, (p - pa) / (pb - pa)) : 1;
      if ((m < 0.5 ? ca : cb) === null) continue;
      const a = rgb(ca ?? cb!), b = rgb(cb ?? ca!);
      for (let j = 0; j < 3; j++) t[i * 4 + j] = a[j]! + (b[j]! - a[j]!) * m;
      t[i * 4 + 3] = 255;
    }
    return t;
  }
  function pintar(w: number, h: number) {
    w = Math.max(1, Math.round(w / ponto));
    h = Math.max(1, Math.round(h / ponto));
    const c = tela.getContext("2d")!;
    tela.width = w;
    tela.height = h;
    const im = c.createImageData(w, h), d = im.data, lut = tabela(), ref = Math.max(w, h) * raio;
    let s = 20261228;
    const sorte = () => ((s = Math.imul(s, 1664525) + 1013904223) >>> 0) / 4294967296;
    for (let y = 0, o = 0; y < h; y++) for (let x = 0; x < w; x++, o += 4) {
      const t = forma === "arco" ? 1 - Math.hypot(x - cx * w, y - cy * h) / ref : y / h + curva * (x / w - 0.5);
      const n = sorte() + sorte() + sorte() - 1.5; // quase um sino: a maioria fica perto, poucos vão longe
      const i = Math.max(0, Math.min(255, Math.round((t + n * ruido * 2) * 255))) * 4, luz = n * 9;
      d[o] = lut[i]! + luz;
      d[o + 1] = lut[i + 1]! + luz;
      d[o + 2] = lut[i + 2]! + luz;
      d[o + 3] = lut[i + 3]!;
    }
    c.putImageData(im, 0, 0);
  }
  $effect(() => {
    let lw = 0, lh = 0;
    const o = new ResizeObserver(() => {
      const w = tela.clientWidth, h = tela.clientHeight;
      // A barra do navegador do celular muda a altura o tempo todo: só redesenha em mudança grande.
      if (!w || !h || (w === lw && Math.abs(h - lh) < 90)) return;
      lw = w;
      lh = h;
      pintar(w, h);
    });
    o.observe(tela);
    return () => o.disconnect();
  });
</script>

<canvas bind:this={tela} aria-hidden="true"></canvas>

<style>canvas { position: absolute; inset: 0; width: 100%; height: 100%; image-rendering: pixelated; pointer-events: none; }</style>
