// Percorre o app num navegador de verdade, com um microfone falso que canta a música de teste.
// Uso: node telas.mjs URL PASTA_DAS_FOTOS MICROFONE.wav   (servidor/tests/ensaio.sh precisa estar no ar)
import { createRequire } from "node:module";
const { chromium, devices } = createRequire(import.meta.url)(process.env.PLAYWRIGHT ?? "playwright");
const [url, fotos, mic] = process.argv.slice(2);
const b = await chromium.launch({ args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-audio-capture=${mic}`, "--autoplay-policy=no-user-gesture-required"] });
const erros = [];
const vigiar = (p, n) => { p.on("console", (m) => m.type() === "error" && erros.push(`${n}: ${m.text()}`)); p.on("pageerror", (e) => erros.push(`${n}: ${e.message}`)); };
const foto = (p, n) => p.screenshot({ path: `${fotos}/${n}.png` });

const casa = await b.newContext({ viewport: { width: 1280, height: 800 }, locale: "pt-BR", permissions: ["microphone"] });
const a = await casa.newPage();
vigiar(a, "anfitrião");
await a.goto(url + "/anfitriao");
await a.getByLabel("Senha").fill("senha-de-teste");
await a.getByRole("button", { name: "Entrar" }).click();
await a.getByRole("link", { name: /Aniversário/ }).click();
await a.getByRole("heading", { name: "Convite" }).waitFor();
const codigo = (await a.locator("p.codigo").textContent()).trim();
await a.waitForTimeout(600);
await foto(a, "evento");

for (const p of (await (await casa.request.get(url + "/api/eventos/1/estado")).json()).fila)
  if (p.dados?.titulo === "Lua Cheia") await casa.request.delete(`${url}/api/eventos/1/pedidos/${p.id}`, { headers: { origin: url } });
const cel = await b.newContext({ ...devices["Pixel 7"], locale: "pt-BR" });
const c = await cel.newPage();
vigiar(c, "celular");
await c.goto(`${url}/e/${codigo}`);
await c.getByLabel(/Seu nome/).fill("Bia");
await foto(c, "convite");
await c.getByRole("button", { name: "Entrar no evento" }).click();
await c.getByLabel("Buscar música").fill("lua cheia");
await c.getByRole("heading", { name: "No YouTube" }).waitFor();
await c.getByText("Sem voz: não dá nota").waitFor();
await foto(c, "busca");
if (!(await c.getByText("Na sua fila").count())) {
  await c.getByRole("button", { name: /Lua Cheia.*Banda Maré/ }).click(); // um toque e pronto
  await c.getByText("na fila.").waitFor();
  await foto(c, "pedir");
}
await c.getByRole("button", { name: "Fila", exact: true }).click();
await c.waitForTimeout(2500);
await foto(c, "fila");

await a.goto(url + "/musicas");
await a.getByRole("button", { name: /Amanheceu/ }).click();
await a.waitForTimeout(500);
await foto(a, "musica");
await a.goto(url + "/ajustes");
await a.waitForTimeout(500);
await foto(a, "ajustes");

await a.goto(url + "/");
await a.waitForTimeout(400);
await foto(a, "eventos");
const e = await b.newPage({ ...devices["Pixel 7"], locale: "pt-BR" });
await e.goto(url);
await e.waitForTimeout(400);
await foto(e, "entrada");

const p = await casa.newPage();
vigiar(p, "palco");
await p.setViewportSize({ width: 1600, height: 900 });
await p.goto(`${url}/palco/1`);
await p.waitForTimeout(400);
await foto(p, "palco-abrir");
await p.getByRole("button", { name: "Abrir palco" }).click();
await p.waitForTimeout(1200);
await foto(p, "palco-saguao");
if (process.env.SO_TELAS) { console.log(erros.join("\n") || "sem erros"); await b.close(); process.exit(); }
await p.getByRole("button", { name: "Cantar agora" }).click();
await p.waitForTimeout(8300);
await foto(p, "palco-cantando");
await p.waitForTimeout(3500);
await foto(p, "palco-cantando2");
await c.waitForTimeout(500);
await foto(c, "celular-ao-vivo");
await p.mouse.move(500, 500); await p.mouse.move(520, 520);
await p.waitForTimeout(500);
await foto(p, "palco-controles");
await p.getByText("lugar da noite").waitFor({ timeout: 45000 });
await p.waitForTimeout(1000);
await foto(p, "palco-nota");
console.log("nota:", (await p.locator(".valor").textContent()).trim(), (await p.locator("dl").innerText()).replace(/\s+/g, " "));
console.log(erros.join("\n") || "sem erros no console");
await b.close();
