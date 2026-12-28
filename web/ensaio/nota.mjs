// A saída de som do palco volta para o "microfone" com 100 ms de atraso, só com a voz original.
// Se sincronia, mudança de tom e nota estiverem certas, o cantor original tira nota alta em qualquer tom.
// Uso: node nota.mjs URL ID_DA_MUSICA PASTA_DAS_FOTOS
import { createRequire } from "node:module";
const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT ?? "playwright");
const [url, musica, fotos] = process.argv.slice(2);
const b = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required"] });
const casa = await b.newContext();
await casa.request.post(url + "/api/admin/entrar", { data: { senha: "senha-de-teste" }, headers: { origin: url } });
const storageState = await casa.storageState();
async function cantar(nome, { voz, instrumental, teclas, minimo, maximo }) {
  const x = await b.newContext({ viewport: { width: 1600, height: 900 }, locale: "pt-BR", storageState });
  await x.addInitScript((aj) => {
    localStorage.setItem("cantoria-palco", JSON.stringify({ ...aj, sozinho: false }));
    const liga = AudioNode.prototype.connect;
    let volta;
    AudioNode.prototype.connect = function (d, ...r) {
      if (d instanceof AudioDestinationNode) {
        volta ??= new MediaStreamAudioDestinationNode(this.context);
        liga.call(this, new DelayNode(this.context, { delayTime: 0.1 })).connect(volta);
      }
      return liga.call(this, d, ...r);
    };
    navigator.mediaDevices.getUserMedia = async () => volta.stream;
  }, { voz, instrumental });
  const req = x.request;
  const ev = (await (await req.post(url + "/api/eventos", { data: { nome: "Teste de nota" }, headers: { origin: url } })).json()).id;
  await req.post(`${url}/api/eventos/${ev}/pedidos`, { data: { musica: +musica, cantor: nome }, headers: { origin: url } });
  const p = await x.newPage();
  p.on("pageerror", (e) => console.log(nome, e.message));
  let atraso = NaN;
  p.on("request", (r) => { if (r.url().endsWith("/notas")) atraso = r.postDataJSON().detalhes.atraso; });
  await p.goto(`${url}/palco/${ev}`);
  await p.getByRole("button", { name: "Abrir o palco" }).click();
  await p.getByRole("button", { name: "Cantar agora" }).click();
  await p.locator(".versos").waitFor();
  await p.waitForTimeout(400);
  for (const t of teclas) await p.keyboard.press(t);
  await p.waitForTimeout(14000);
  await p.screenshot({ path: `${fotos}/nota-${nome}.png` });
  await p.getByText("lugar da noite").waitFor({ timeout: 45000 }).catch(() => {});
  const nota = +((await p.locator(".valor").textContent({ timeout: 1000 }).catch(() => "0")) ?? "0").replace(",", ".");
  const ok = nota >= minimo && nota <= maximo;
  console.log(ok ? "certo " : "ERRADO", nome, nota, `atraso ${atraso}`, (await p.locator("dl").innerText({ timeout: 1000 }).catch(() => "")).replace(/\s+/g, " "));
  await req.delete(`${url}/api/eventos/${ev}`, { headers: { origin: url } });
  await x.close();
  return ok;
}
const A = (n, t) => Array(n).fill(t);
const r = await Promise.all([
  cantar("original", { voz: 1, instrumental: 0, teclas: [], minimo: 85, maximo: 100 }),
  cantar("tom-mais-3", { voz: 1, instrumental: 0, teclas: A(3, "ArrowUp"), minimo: 80, maximo: 100 }),
  cantar("tom-menos-4", { voz: 1, instrumental: 0, teclas: A(4, "ArrowDown"), minimo: 80, maximo: 100 }),
  cantar("so-instrumental", { voz: 0, instrumental: 1, teclas: [], minimo: 0, maximo: 45 }),
]);
await b.close();
process.exit(r.every(Boolean) ? 0 : 1);
