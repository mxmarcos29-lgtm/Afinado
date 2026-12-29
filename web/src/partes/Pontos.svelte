<script module lang="ts">
  /** Um desenho já mediu e esta máquina não tem placa de vídeo: os próximos nem tentam se mexer. */
  let semPlaca = false;
</script>

<script lang="ts">
  import { onMount } from "svelte";
  import type { Parada } from "../lib/cores";
  /**
   * Meio-tom, como em cartaz impresso: só cores chapadas, e uma passa para a outra por pontos que crescem até se juntar.
   * Primeiro a forma, que é um número por lugar da tela: a posição na lista de cores. Cada ponto da grade lê esse número
   * no próprio centro e tira dali o tamanho, por isso fica sempre redondo. A onda move a forma; a grade fica parada.
   * "arco": da borda para o centro (cx, cy). "faixa": uma fita ondulada com a crista em cy e a espessura em alturas da tela.
   * "linha": de cima para baixo. "capa": mede o texto (livre) e enche o resto da tela, com um arco ao lado ou a fita embaixo.
   */
  let { forma = "linha", paradas, cx = 0.91, cy = 0.97, tamanho = 0.9, inverte = false, onda = 0, cela = 0, livre }: {
    forma?: "arco" | "faixa" | "linha" | "capa"; paradas: Parada[]; cx?: number; cy?: number; tamanho?: number;
    /** Na linha, conta de baixo para cima. */ inverte?: boolean;
    /** Quanto a onda empurra as cores. Zero é um quadro parado. */ onda?: number;
    /** Distância entre os pontos, em pixels da página. Zero acompanha o tamanho da tela. */ cela?: number;
    /** O que fica sempre sobre a cor de fora. */ livre?: HTMLElement;
  } = $props();
  let tela: HTMLCanvasElement;
  const VOLTA = 26; // segundos para uma onda passar

  const VERTICE = `#version 300 es
void main() { gl_Position = vec4(vec2((gl_VertexID << 1) & 2, gl_VertexID & 2) * 2.0 - 1.0, 0, 1); }`;
  const PONTO = `#version 300 es
precision highp float; precision highp int;
uniform vec2 area, centro; uniform float raio, onda, fase, cela; uniform int forma, quantas; uniform bool inverte;
uniform vec4 cores[6]; uniform float lugares[6];
out vec4 cor;
const float VOLTA = 6.2831853;
const mat2 GIRO = mat2(0.8771, 0.4802, -0.4802, 0.8771); // 28,7 graus
float lugar(vec2 p) {
  if (forma == 0) return inverte ? 1.0 - p.y / area.y : p.y / area.y;
  if (forma == 1) {
    vec2 v = p - centro * area;
    float d = length(v) / raio, a = atan(v.y, v.x);
    // no centro todos os ângulos se encontram: a onda some ali para não deixar uma costura
    return 0.86 - d + onda * smoothstep(0.0, 0.45, d) * (sin(VOLTA * (d * 1.1 - fase) + 1.3 * sin(a * 2.0)) + 0.4 * sin(VOLTA * (d * 2.3 - fase) - a * 3.0));
  }
  float u = sqrt(area.x * area.y), x = p.x / u;
  float crista = 0.8 * cos(VOLTA * ((x - 0.8) / 1.12 - fase)) + 0.2 * cos(VOLTA * ((x - 0.8) / 0.56 - fase));
  return (p.y - centro.y * area.y - onda * u * (1.0 - crista)) / raio;
}
void main() {
  vec2 p = vec2(gl_FragCoord.x, area.y - gl_FragCoord.y), g = transpose(GIRO) * p / cela, b = floor(g);
  float onde[4], longe[4];
  for (int i = 0; i < 4; i++) { // os quatro pontos em volta: os de mais longe nunca chegam aqui
    vec2 c = b + vec2(i & 1, i >> 1);
    onde[i] = lugar(GIRO * c * cela);
    longe[i] = distance(g, c) * cela;
  }
  cor = cores[0];
  for (int j = 1; j < quantas; j++) {
    float tinta = 0.0;
    for (int i = 0; i < 4; i++) {
      float f = ((onde[i] - lugares[j - 1]) / (lugares[j] - lugares[j - 1]) - 0.14) / 0.72;
      if (f > 0.0) tinta = max(tinta, clamp(0.74 * cela * pow(min(f, 1.0), 0.65) - longe[i] + 0.5, 0.0, 1.0));
    }
    cor = mix(cor, cores[j], tinta);
  }
}`;

  const passo = (w: number, h: number) => cela || Math.max(12, Math.sqrt(w * h) / 36);
  function moldar(w: number, h: number) {
    if (forma !== "capa") return { forma, cx, cy, tamanho };
    const t = livre?.getBoundingClientRect(), k = tela.getBoundingClientRect(), folga = passo(w, h);
    const x = t ? t.right - k.left : w / 2, y = t ? t.bottom - k.top : h / 2;
    if (w > 1.1 * h && x < 0.62 * w) {
      const longe = Math.hypot(1.04 * w - x, 1.1 * h - y) - folga;
      return { forma: "arco" as const, cx: 1.04, cy: 1.1, tamanho: longe / (0.86 + 1.4 * onda) / 1.07 / Math.sqrt(w * h) };
    }
    const crista = Math.min(0.82, y / h + folga / h);
    return { forma: "faixa" as const, cx, cy: crista, tamanho: Math.max(0.5, 1.1 - crista) };
  }

  /** Navegador sem WebGL: as mesmas cores em faixas lisas. */
  function liso() {
    const w = tela.clientWidth, h = tela.clientHeight, { forma, cx, cy, tamanho } = moldar(w, h), r = tamanho * Math.sqrt(w * h);
    const onde = (p: number) => (forma === "arco" ? (0.86 - p) * 100 : forma === "faixa" ? 100 * (cy + p * tamanho) : (inverte ? 1 - p : p) * 100);
    const c = paradas.map(([p, x]) => [onde(p), x ?? "transparent"] as const).sort((a, b) => a[0] - b[0]).map(([p, x]) => `${x} ${p}%`).join(", ");
    tela.style.background = forma === "arco" ? `radial-gradient(${1.07 * r}px circle at ${cx * 100}% ${cy * 100}%, ${c})` : `linear-gradient(${c})`;
  }

  let refazer = () => {};
  $effect(() => {
    void [cx, cy, tamanho, onda];
    refazer();
    if (!livre) return;
    const olha = new ResizeObserver(() => refazer());
    olha.observe(livre);
    return () => olha.disconnect();
  });
  onMount(() => {
    const gl = tela.getContext("webgl2", { antialias: false, depth: false, powerPreference: "low-power" });
    if (!gl) { liso(); return; }
    let anda = onda > 0 && !semPlaca;
    const custos: number[] = [];
    let prog: WebGLProgram, quadro = 0, ultimo = 0, vendo = false, vivo = true, lw = 0, lh = 0;
    const u = (n: string) => gl.getUniformLocation(prog, n);

    function montar() {
      prog = gl!.createProgram();
      for (const [tipo, fonte] of [[gl!.VERTEX_SHADER, VERTICE], [gl!.FRAGMENT_SHADER, PONTO]] as const) {
        const s = gl!.createShader(tipo)!;
        gl!.shaderSource(s, fonte);
        gl!.compileShader(s);
        gl!.attachShader(prog, s);
      }
      gl!.linkProgram(prog);
      if (!gl!.getProgramParameter(prog, gl!.LINK_STATUS)) { if (!gl!.isContextLost()) console.error(gl!.getProgramInfoLog(prog)); return; }
      gl!.useProgram(prog);
      const c = paradas.flatMap(([, x]) => (x ? [1, 3, 5].map((i) => parseInt(x.slice(i, i + 2), 16) / 255).concat(1) : [0, 0, 0, 0]));
      gl!.uniform4fv(u("cores"), c);
      gl!.uniform1fv(u("lugares"), paradas.map(([p]) => p));
      gl!.uniform1i(u("quantas"), paradas.length);
      gl!.uniform1i(u("inverte"), inverte ? 1 : 0);
    }
    function pintar(ms: number) {
      gl!.uniform1f(u("fase"), (ms / 1000 / VOLTA) % 1);
      gl!.drawArrays(gl!.TRIANGLES, 0, 3);
    }
    function medir() {
      const w = tela.clientWidth, h = tela.clientHeight, px = devicePixelRatio;
      if (!w || !h) return;
      // A barra do navegador do celular muda a altura o tempo todo: só refaz em mudança grande.
      if (w !== lw || Math.abs(h - lh) >= 90) {
        lw = w;
        lh = h;
        tela.width = Math.round(w * px);
        tela.height = Math.round(h * px);
        gl!.viewport(0, 0, tela.width, tela.height);
        gl!.uniform2f(u("area"), tela.width, tela.height);
      }
      const { forma, cx, cy, tamanho } = moldar(lw, lh);
      gl!.uniform1i(u("forma"), ["linha", "arco", "faixa"].indexOf(forma));
      gl!.uniform2f(u("centro"), cx, cy);
      gl!.uniform1f(u("onda"), onda);
      gl!.uniform1f(u("raio"), tamanho * (forma === "arco" ? 1.07 * Math.sqrt(tela.width * tela.height) : tela.height));
      gl!.uniform1f(u("cela"), px * passo(lw, lh));
      pintar(performance.now());
    }
    const parado = matchMedia("(prefers-reduced-motion: reduce)");
    function rodar(ms: number) {
      quadro = requestAnimationFrame(rodar);
      if (ms - ultimo < 32) return; // a onda é lenta: 30 quadros bastam
      ultimo = ms;
      const antes = performance.now();
      pintar(ms);
      if (custos.length < 3) {
        // Sem placa de vídeo quem desenha é o processador, e ele é da voz de quem canta: fica um quadro parado.
        gl!.readPixels(0, 0, 1, 1, gl!.RGBA, gl!.UNSIGNED_BYTE, new Uint8Array(4)); // espera o desenho acabar
        custos.push(performance.now() - antes);
        if (custos.length === 3 && custos.sort((a, b) => a - b)[1]! > 12) { semPlaca = true; anda = false; cancelAnimationFrame(quadro); }
      }
    }
    function ligar() {
      cancelAnimationFrame(quadro);
      if (vivo && vendo && anda && !parado.matches) quadro = requestAnimationFrame(rodar);
    }
    const some = (e: Event) => { e.preventDefault(); cancelAnimationFrame(quadro); };
    const volta = () => { if (!vivo) return; montar(); lw = 0; medir(); ligar(); };
    const olho = new IntersectionObserver(([e]) => { vendo = !!e?.isIntersecting; ligar(); });
    const regua = new ResizeObserver(medir);
    montar();
    medir();
    olho.observe(tela);
    regua.observe(tela);
    refazer = medir;
    parado.addEventListener("change", ligar);
    tela.addEventListener("webglcontextlost", some);
    tela.addEventListener("webglcontextrestored", volta);
    return () => {
      vivo = false;
      refazer = () => {};
      cancelAnimationFrame(quadro);
      olho.disconnect();
      regua.disconnect();
      parado.removeEventListener("change", ligar);
      gl.getExtension("WEBGL_lose_context")?.loseContext(); // o navegador só deixa alguns abertos de uma vez
    };
  });
</script>

<canvas bind:this={tela} aria-hidden="true"></canvas>

<style>canvas { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; }</style>
