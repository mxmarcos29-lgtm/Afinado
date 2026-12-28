<script lang="ts">
  import { onMount } from "svelte";
  import { tabela, type Parada } from "../lib/cores";
  /**
   * Degradê granulado, desenhado na placa de vídeo. Primeiro a forma, que é um número por ponto: o lugar dele na lista
   * de cores. O grão empurra esse número para os lados, e só então ele vira cor. Assim as cores se espalham umas nas
   * outras, sem véu cinza por cima. A onda move a forma; o grão fica parado.
   * "arco": da borda escura para o centro (cx, cy). "linha": 0 em cima e 1 embaixo. Cor nula é transparente.
   */
  let { forma = "linha", paradas, ruido = 0.09, cx = 0.91, cy = 0.97, tamanho = 0.9, curva = 0, onda = 0, ponto = 1 }: {
    forma?: "arco" | "linha"; paradas: Parada[]; ruido?: number; cx?: number; cy?: number; tamanho?: number; curva?: number;
    /** Quanto a onda empurra as cores. Zero é um quadro parado. */ onda?: number;
    /** Tamanho do grão, em pontos da tela. */ ponto?: number;
  } = $props();
  let tela: HTMLCanvasElement;
  const VOLTA = 26; // segundos para uma onda passar

  const VERTICE = `#version 300 es
void main() { gl_Position = vec4(vec2((gl_VertexID << 1) & 2, gl_VertexID & 2) * 2.0 - 1.0, 0, 1); }`;
  const PONTO = `#version 300 es
precision highp float; precision highp int;
uniform vec2 area, centro; uniform float raio, ruido, curva, onda, fase, cela; uniform bool arco; uniform sampler2D cores;
out vec4 cor;
uvec3 sorte(uvec3 v) { // pcg3d: não repete desenho e dá igual em qualquer placa
  v = v * 1664525u + 1013904223u; v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
  v ^= v >> 16u; v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y; return v;
}
void main() {
  vec2 c = floor(vec2(gl_FragCoord.x, area.y - gl_FragCoord.y) / cela), p = (c + 0.5) * cela;
  float t;
  if (arco) {
    vec2 v = p - centro * area;
    float d = length(v) / raio, a = atan(v.y, v.x);
    // no centro todos os ângulos se encontram: a onda some ali para não deixar uma costura
    t = 0.86 - d + onda * smoothstep(0.0, 0.45, d) * (sin(6.28318 * (d * 1.1 - fase) + 1.3 * sin(a * 2.0)) + 0.4 * sin(6.28318 * (d * 2.3 - fase) - a * 3.0));
  } else t = p.y / area.y + curva * (p.x / area.x - 0.5);
  vec3 n = vec3(sorte(uvec3(uvec2(c), 7u)) >> 8u) / 16777216.0;
  t += (n.x + n.y + n.z - 1.5) * 2.0 * ruido; // quase um sino: a maioria fica perto, poucos vão longe
  cor = texture(cores, vec2(clamp(t, 0.0, 1.0) * (1023.0 / 1024.0) + 0.5 / 1024.0, 0.5));
}`;

  /** Navegador sem WebGL: o mesmo degradê, liso. */
  function liso() {
    const c = (inverte: boolean) => paradas.map(([p, x]) => [inverte ? (0.86 - p) * 100 : p * 100, x ?? "transparent"] as const)
      .sort((a, b) => a[0] - b[0]).map(([p, x]) => `${x} ${p}%`).join(", ");
    const r = 1.07 * tamanho * Math.sqrt(tela.clientWidth * tela.clientHeight);
    tela.style.background = forma === "arco"
      ? `radial-gradient(${r}px circle at ${cx * 100}% ${cy * 100}%, ${c(true)})` : `linear-gradient(${c(false)})`;
  }

  onMount(() => {
    const gl = tela.getContext("webgl2", { antialias: false, depth: false, powerPreference: "low-power" });
    if (!gl) { liso(); return; }
    let anda = onda > 0;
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
      gl!.bindTexture(gl!.TEXTURE_2D, gl!.createTexture());
      gl!.texImage2D(gl!.TEXTURE_2D, 0, gl!.RGBA, 1024, 1, 0, gl!.RGBA, gl!.UNSIGNED_BYTE, tabela(paradas));
      for (const p of [gl!.TEXTURE_MIN_FILTER, gl!.TEXTURE_MAG_FILTER]) gl!.texParameteri(gl!.TEXTURE_2D, p, gl!.NEAREST);
      gl!.uniform2f(u("centro"), cx, cy);
      gl!.uniform1f(u("ruido"), ruido);
      gl!.uniform1f(u("curva"), curva);
      gl!.uniform1f(u("onda"), onda);
      gl!.uniform1i(u("arco"), forma === "arco" ? 1 : 0);
    }
    function pintar(ms: number) {
      gl!.uniform1f(u("fase"), (ms / 1000 / VOLTA) % 1);
      gl!.drawArrays(gl!.TRIANGLES, 0, 3);
    }
    function medir() {
      const w = tela.clientWidth, h = tela.clientHeight, px = devicePixelRatio;
      // A barra do navegador do celular muda a altura o tempo todo: só refaz em mudança grande.
      if (!w || !h || (w === lw && Math.abs(h - lh) < 90)) return;
      lw = w;
      lh = h;
      tela.width = Math.round(w * px);
      tela.height = Math.round(h * px);
      gl!.viewport(0, 0, tela.width, tela.height);
      gl!.uniform2f(u("area"), tela.width, tela.height);
      gl!.uniform1f(u("raio"), 1.07 * tamanho * Math.sqrt(tela.width * tela.height));
      gl!.uniform1f(u("cela"), Math.max(1, Math.round(ponto * px))); // sempre pontos inteiros, para o grão ficar nítido
      pintar(performance.now());
    }
    const parado = matchMedia("(prefers-reduced-motion: reduce)");
    function rodar(ms: number) {
      quadro = requestAnimationFrame(rodar);
      if (ms - ultimo < 32) return; // a onda é lenta: 30 quadros bastam
      ultimo = ms;
      const antes = performance.now();
      pintar(ms);
      if (custos.length < 5) {
        // Sem placa de vídeo quem desenha é o processador, e ele é da voz de quem canta: fica um quadro parado.
        gl!.readPixels(0, 0, 1, 1, gl!.RGBA, gl!.UNSIGNED_BYTE, new Uint8Array(4)); // espera o desenho acabar
        custos.push(performance.now() - antes);
        if (custos.length === 5 && custos.sort((a, b) => a - b)[2]! > 12) { anda = false; cancelAnimationFrame(quadro); }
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
    parado.addEventListener("change", ligar);
    tela.addEventListener("webglcontextlost", some);
    tela.addEventListener("webglcontextrestored", volta);
    return () => {
      vivo = false;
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
