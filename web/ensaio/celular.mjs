// Palco sem microfone; um segundo navegador faz o papel do celular e "canta" a voz original no próprio microfone.
// Uso: node celular.mjs URL ID_DA_MUSICA VOZ.flac PASTA_DAS_FOTOS
import { createRequire } from "node:module";
const { chromium, devices } = createRequire(import.meta.url)(process.env.PLAYWRIGHT ?? "playwright");
const [url, musica, voz, fotos] = process.argv.slice(2);
const b = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required"] });
const origin = { origin: url };
const erros = [];
const casa = await b.newContext({ viewport: { width: 1600, height: 900 }, locale: "pt-BR" });
await casa.request.post(url + "/api/admin/entrar", { data: { senha: "senha-de-teste" }, headers: origin });
const ev = (await (await casa.request.post(url + "/api/eventos", { data: { nome: "Teste do celular" }, headers: origin })).json()).id;
const { evento } = await (await casa.request.get(`${url}/api/eventos/${ev}/estado`)).json();
await casa.addInitScript(() => {
  localStorage.setItem("cantoria-palco", JSON.stringify({ sozinho: false }));
  navigator.mediaDevices.getUserMedia = async () => { throw new DOMException("", "NotFoundError"); };
  const toca = AudioBufferSourceNode.prototype.start;
  AudioBufferSourceNode.prototype.start = function (quando = 0, de = 0, ...r) {
    window.__ini ??= Date.now() + (quando - this.context.currentTime - de) * 1000;
    return toca.call(this, quando, de, ...r);
  };
});
const cel = await b.newContext({ ...devices["Pixel 7"], locale: "pt-BR" });
await cel.route("**/__voz", (r) => r.fulfill({ path: voz, contentType: "audio/flac" }));
await cel.addInitScript(() => {
  navigator.mediaDevices.getUserMedia = async () => {
    const c = (window.__ctx = new AudioContext());
    window.__boca = new MediaStreamAudioDestinationNode(c);
    window.__buf = await c.decodeAudioData(await (await fetch("/__voz")).arrayBuffer());
    return window.__boca.stream;
  };
  window.__cantar = (ini) => {
    const f = new AudioBufferSourceNode(window.__ctx, { buffer: window.__buf });
    f.connect(window.__boca);
    const ja = (Date.now() - ini) / 1000;
    f.start(window.__ctx.currentTime + Math.max(0, -ja), Math.max(0, ja));
  };
});
const c = await cel.newPage(), p = await casa.newPage();
for (const [n, x] of [["celular", c], ["palco", p]]) x.on("pageerror", (e) => erros.push(`${n}: ${e.message}`));
await c.goto(`${url}/e/${evento.codigo}`);
await c.getByLabel(/Seu nome/).fill("Bia");
await c.getByRole("button", { name: "Escolher músicas" }).click();
await c.getByLabel("Buscar música").waitFor();
const pedido = await cel.request.post(`${url}/api/eventos/${ev}/pedidos`, { data: { musica: +musica, cantor: "Bia" }, headers: origin });
if (!pedido.ok()) throw new Error(await pedido.text());
await p.goto(`${url}/palco/${ev}`);
await p.getByRole("button", { name: "Abrir o palco" }).click();
await p.getByText("use o celular como microfone").waitFor({ timeout: 8000 });
await p.waitForTimeout(500);
await p.screenshot({ path: `${fotos}/celular-palco-saguao.png` });
await p.getByRole("button", { name: "Cantar agora" }).click();
await c.getByRole("button", { name: "Usar este celular" }).click();
await c.getByText("Ouvindo você").waitFor();
await p.waitForFunction(() => window.__ini);
await c.evaluate((i) => window.__cantar(i), await p.evaluate(() => window.__ini));
await p.waitForTimeout(12000);
await Promise.all([c.screenshot({ path: `${fotos}/celular-cantando.png` }), p.screenshot({ path: `${fotos}/celular-palco.png` })]);
let atraso;
p.on("request", (r) => { if (r.url().endsWith("/notas")) atraso = r.postDataJSON().detalhes.atraso; });
await p.getByText("lugar da noite").waitFor({ timeout: 45000 });
const nota = +(await p.locator(".valor").textContent()).replace(",", ".");
console.log(nota >= 85 ? "certo" : "ERRADO", nota, "atraso", atraso, (await p.locator("dl").innerText()).replace(/\s+/g, " "), erros.join("\n"));
await casa.request.delete(`${url}/api/eventos/${ev}`, { headers: origin });
await b.close();
process.exit(nota >= 85 && !erros.length ? 0 : 1);
