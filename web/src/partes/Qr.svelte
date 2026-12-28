<script lang="ts">
  import { encode } from "uqr";
  let { texto }: { texto: string } = $props();
  const q = $derived(encode(texto, { border: 2 }));
  const d = $derived(q.data.flatMap((l, y) => l.map((v, x) => (v ? `M${x} ${y}h1v1h-1z` : ""))).join(""));
</script>

<svg viewBox="0 0 {q.size} {q.size}" role="img" aria-label="QR code para {texto}" shape-rendering="crispEdges"><rect width={q.size} height={q.size} fill="#fff" /><path {d} fill="#07080f" /></svg>

<style>svg { display: block; width: 100%; border-radius: 12px; }</style>
