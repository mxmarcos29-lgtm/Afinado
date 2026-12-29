// O palco no notebook: baixar antes da festa, parar, continuar, e cantar sem buscar nada na hora.
// Uso: node notebook.mjs URL_DO_NAS URL_DO_PROGRAMA MUSICA_1 MUSICA_2 MUSICA_3 PASTA_DAS_FOTOS
import { createRequire } from "node:module";
const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT ?? "playwright");
const [nas, aqui, m1, m2, m3, fotos] = process.argv.slice(2);
const b = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required", "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"] });
const casa = await b.newContext(), headers = { origin: nas };
await casa.request.post(nas + "/api/admin/entrar", { data: { senha: "senha-de-teste" }, headers });
const { id } = await (await casa.request.post(nas + "/api/eventos", { data: { nome: "Festa fora" }, headers })).json();
const pedir = (m, cantor) => casa.request.post(`${nas}/api/eventos/${id}/pedidos`, { data: { musica: +m, cantor }, headers });
const x = await b.newContext({ viewport: { width: 1366, height: 768 }, locale: "pt-BR" }), p = await x.newPage(), erros = [];
const buscadas = [];
p.on("pageerror", (e) => erros.push(e.message));
p.on("request", (r) => { if (/\/midia\/\d+\/(voz|instrumental|original|video)/.test(r.url())) buscadas.push(new URL(r.url()).pathname); });
const certo = (ok, o) => { if (!ok) throw new Error(o); console.log("certo ", o); };
const guardadas = () => p.evaluate(async () => (await (await caches.open("cantoria-musicas")).keys()).map((r) => new URL(r.url).pathname).filter((u) => u.startsWith("/inteira/")));
let sai = 0;
try {
  await pedir(m1, "Ana"); await pedir(m2, "Bia");
  await x.addInitScript(() => { if (!localStorage.getItem("cantoria-palco")) localStorage.setItem("cantoria-palco", JSON.stringify({ sozinho: false })); });
  await p.goto(`${aqui}/palco/${id}`);
  await p.locator("input[type=password]").fill("senha-de-teste");
  await p.keyboard.press("Enter");
  const baixar = p.getByRole("button", { name: "Baixar músicas" });
  await baixar.waitFor();
  certo(await p.evaluate(() => isSecureContext && !!navigator.mediaDevices), "microfone liberado pelo programa");
  await p.waitForTimeout(500);
  await p.screenshot({ path: `${fotos}/nb-antes.png` });
  const lugar = async () => (await p.getByRole("button", { name: "Abrir palco" }).boundingBox()).y, y = await lugar();
  await baixar.click();
  await p.getByText(/Baixando 1 de 2: /).waitFor();
  await p.waitForFunction(() => document.querySelector("progress")?.value > 0.15);
  await p.screenshot({ path: `${fotos}/nb-baixando.png` });
  certo((await lugar()) === y, "nada pulou de lugar");
  // Na rede de casa pode acabar antes do toque. Para provar o parar, use o programa ligado a um endereço lento.
  const parou = await p.getByRole("button", { name: "Parar download" }).click({ timeout: 1500 }).then(() => baixar.waitFor({ timeout: 3000 })).then(() => true, () => false);
  certo(!(await p.getByRole("alert").count()), parou ? "parar não é erro" : "baixou antes de dar para parar");
  const antes = buscadas.length;
  if (parou) await baixar.click();
  const ini = Date.now();
  await p.getByText("As 2 músicas da fila estão neste computador.").waitFor({ timeout: 60000 });
  console.log(`       baixou o resto em ${((Date.now() - ini) / 1000).toFixed(1)} s, ${buscadas.length - antes} arquivos`);
  await p.screenshot({ path: `${fotos}/nb-pronto.png` });
  await p.reload();
  await p.getByText("As 2 músicas da fila estão neste computador.").waitFor();
  certo((await guardadas()).length === 2, "continuam lá depois de recarregar");

  buscadas.length = 0;
  await p.getByRole("button", { name: "Abrir palco" }).click();
  const t0 = Date.now();
  await p.getByRole("button", { name: "Cantar agora" }).click();
  await p.locator(".fundo video").waitFor({ state: "attached" });
  console.log(`       a música começou em ${Date.now() - t0} ms`);
  certo((await p.locator(".fundo video").getAttribute("src")).startsWith("blob:"), "vídeo saiu do notebook");
  await p.waitForFunction(() => document.querySelector(".fundo video").currentTime > 1);
  certo(!buscadas.length, "nada foi buscado no NAS para tocar");
  // um pedido novo, fora das baixadas, chega antes da vez
  await pedir(m3, "Caio");
  await casa.request.post(`${nas}/api/eventos/${id}/palco`, { data: { acao: "x" }, headers }).catch(() => {});
  const fila = (await (await casa.request.get(`${nas}/api/eventos/${id}/estado`)).json()).fila;
  await casa.request.delete(`${nas}/api/pedidos/${fila.find((f) => f.cantor === "Bia").id}`, { headers });
  await p.waitForFunction(async (m) => (await (await caches.open("cantoria-musicas")).keys()).some((r) => r.url.includes(`/inteira/${m}/`)), m3, { timeout: 45000 });
  certo(true, "a próxima chegou enquanto a outra tocava");
  await p.mouse.move(300, 300);
  await p.getByRole("button", { name: "Microfone e ajustes do palco" }).click();
  await p.getByText(/Músicas neste computador: \d+ MB/).scrollIntoViewIfNeeded();
  await p.waitForTimeout(400);
  await p.screenshot({ path: `${fotos}/nb-ajustes.png` });
  await p.getByRole("button", { name: "Apagar músicas baixadas" }).click();
  await p.getByRole("button", { name: "Apagar músicas baixadas" }).click();
  await p.getByText("Músicas apagadas deste computador.").waitFor();
  certo(!(await guardadas()).length, "apagou tudo");
  certo(!erros.length, "sem erros na página " + erros.join(" "));
} catch (e) { console.log("ERRADO", e.message.slice(0, 400), erros.join("\n")); await p.screenshot({ path: `${fotos}/nb-falha.png` }); sai = 1; }
await casa.request.delete(`${nas}/api/eventos/${id}`, { headers });
await b.close();
process.exit(sai);
