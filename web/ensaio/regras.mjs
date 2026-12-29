// Confere a lista final das regras de interface em todas as telas: celular e computador, tema claro e escuro.
// Uso: node regras.mjs URL PASTA_DAS_FOTOS   (evento 1 com músicas na fila)
import { createRequire } from "node:module";
import { mkdirSync } from "node:fs";
const req = createRequire(import.meta.url);
const { chromium, devices } = req(process.env.PLAYWRIGHT ?? "playwright");
const axe = req.resolve("axe-core/axe.min.js");
const [url, fotos] = process.argv.slice(2);
mkdirSync(fotos, { recursive: true });
const b = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required", "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] });
const headers = { origin: url }, problemas = [];
const eu = await b.newContext();
await eu.request.post(url + "/api/admin/entrar", { data: { senha: "senha-de-teste" }, headers });
const admin = await eu.storageState();
const { evento, fila } = await (await eu.request.get(url + "/api/eventos/1/estado")).json();

async function conferir(p, nome) {
  await p.waitForTimeout(450);
  await p.screenshot({ path: `${fotos}/${nome}.png` });
  if (!(await p.evaluate(() => !!window.axe))) await p.addScriptTag({ path: axe }).catch(() => {});
  const r = await p.evaluate(async () => {
    const o = [];
    if (window.axe) for (const v of (await axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21aa"] })).violations)
      for (const n of v.nodes) o.push(`${v.id}: ${n.target} ${(n.any[0]?.message ?? "").slice(0, 130)}`);
    if (document.documentElement.scrollWidth > innerWidth) o.push(`sobra para o lado: ${document.documentElement.scrollWidth - innerWidth}px`);
    const raiz = document.querySelector("dialog[open]") ?? document;
    for (const e of raiz.querySelectorAll("button, a, input, select, textarea")) {
      const q = (e.type === "checkbox" ? e.closest("label") : e).getBoundingClientRect();
      if (q.width && (q.height < 39.5 || q.width < 39.5)) o.push(`alvo pequeno ${Math.round(q.width)}x${Math.round(q.height)}: ${e.ariaLabel || e.textContent.trim().slice(0, 30)}`);
    }
    if (window.__pulou > 0.02) o.push(`pulou de lugar: ${window.__pulou.toFixed(3)} ${window.__quem}`);
    window.__pulou = 0;
    return o;
  });
  for (const x of new Set(r)) problemas.push(`${nome}: ${x}`);
}
async function volta(aparelho, tema) {
  const base = { ...(aparelho === "cel" ? devices["Pixel 7"] : { viewport: { width: 1280, height: 800 } }), colorScheme: tema, locale: "pt-BR" };
  const espia = () => {
    window.__pulou = 0;
    new PerformanceObserver((l) => { for (const e of l.getEntries()) if (!e.hadRecentInput) { window.__pulou += e.value; window.__quem = e.sources.map((s) => s.node?.className || s.node?.nodeName).join(","); } }).observe({ type: "layout-shift", buffered: true });
  };
  const cg = await b.newContext(base), ca = await b.newContext({ ...base, storageState: admin });
  for (const c of [cg, ca]) { await c.addInitScript(espia); await c.route("https://i.ytimg.com/**", (r) => r.abort()); }
  const n = (x) => `${x}-${aparelho}-${tema === "dark" ? "escuro" : "claro"}`;
  const g = await cg.newPage(), a = await ca.newPage();
  for (const p of [g, a]) p.on("pageerror", (e) => problemas.push(`${n("erro")}: ${e.message}`));
  await Promise.all([(async () => {
    await g.goto(url);
    await conferir(g, n("entrada"));
    await g.getByLabel("Código do evento").pressSequentially("ZZZZZZ");
    await g.getByRole("alert").filter({ hasText: /\S/ }).waitFor();
    await conferir(g, n("entrada-erro"));
    await g.goto(`${url}/e/${evento.codigo}`);
    await g.getByLabel("Seu nome").fill("Lia");
    await conferir(g, n("convite"));
    await g.keyboard.press("Enter");
    await g.getByLabel("Buscar música").fill("lua cheia");
    await g.getByText("Sem voz: não dá nota").waitFor();
    await conferir(g, n("busca"));
    await g.getByRole("button", { name: /Forró do Portão/ }).click();
    await conferir(g, n("pedido"));
    for (const x of ["Fila", "Minhas", "Notas"]) { await g.locator(".abas").getByRole("button", { name: x }).click(); await conferir(g, n(x.toLowerCase())); }
    await g.locator(".abas").getByRole("button", { name: "Minhas" }).click();
    if (await g.locator(".tela").getByRole("button", { name: /Forró/ }).count()) { await g.locator(".tela").getByRole("button", { name: /Forró/ }).click(); await conferir(g, n("minha-folha")); await g.keyboard.press("Escape"); }
    await g.getByRole("button", { name: "Sair" }).click();
    await conferir(g, n("sair"));
  })(), (async () => {
    await a.goto(url);
    await a.getByRole("link", { name: /Aniversário/ }).waitFor();
    await conferir(a, n("eventos"));
    await a.getByRole("link", { name: /Aniversário/ }).click();
    await a.getByRole("heading", { name: "Convite" }).waitFor();
    await conferir(a, n("evento"));
    await a.getByRole("button", { name: /^1 / }).click();
    await conferir(a, n("evento-menu"));
    await a.keyboard.press("Escape");
    await a.getByRole("button", { name: "Mudar regras" }).click();
    await a.getByRole("button", { name: "Apagar evento" }).click();
    await conferir(a, n("regras-apagar"));
    if (await a.locator("dialog[open]").count() !== 1) problemas.push(`${n("regras")}: janela sobre janela`);
    await a.keyboard.press("Escape");
    await a.goto(url + "/musicas");
    await a.getByRole("button", { name: /Amanheceu/ }).waitFor();
    await conferir(a, n("musicas"));
    await a.getByLabel("Buscar música").fill("lua cheia");
    await a.getByText("Sem voz: não dá nota").waitFor();
    await conferir(a, n("musicas-busca"));
    await a.getByLabel("Buscar música").fill("");
    await a.getByRole("button", { name: /Amanheceu/ }).click();
    await conferir(a, n("musica"));
    await a.goto(url + "/ajustes");
    await a.getByText("GB livres").waitFor();
    await conferir(a, n("ajustes"));
    if (tema === "light") {
      await a.goto(url + "/palco/1");
      await a.getByRole("button", { name: "Abrir palco" }).waitFor();
      await conferir(a, n("palco-abrir"));
    }
  })()]);
}
try {
  await Promise.all([volta("cel", "light"), volta("cel", "dark"), volta("pc", "light"), volta("pc", "dark")]);
} catch (e) { problemas.push(`parou: ${e.message.slice(0, 300)}`); }
// limpa os pedidos desta conferência
const antes = new Set(fila.map((p) => p.id));
for (const p of (await (await eu.request.get(url + "/api/eventos/1/estado")).json()).fila) if (!antes.has(p.id)) await eu.request.delete(`${url}/api/eventos/1/pedidos/${p.id}`, { headers });
await b.close();
console.log(problemas.length ? problemas.sort().join("\n") : "tudo certo");
process.exit(problemas.length ? 1 : 0);
