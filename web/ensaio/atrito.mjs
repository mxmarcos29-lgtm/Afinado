// O caminho de quem está na festa, inclusive quando algo dá errado.
// Uso: node atrito.mjs URL MUSICA_1 MUSICA_2 PASTA_DAS_FOTOS   (as duas músicas prontas e com nota)
import { createRequire } from "node:module";
const { chromium, devices } = createRequire(import.meta.url)(process.env.PLAYWRIGHT ?? "playwright");
const [url, m1, m2, fotos] = process.argv.slice(2);
const b = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required"] });
const headers = { origin: url }, eventos = [], erros = [];
const casa = await b.newContext({ viewport: { width: 1600, height: 900 }, locale: "pt-BR" });
await casa.request.post(url + "/api/admin/entrar", { data: { senha: "senha-de-teste" }, headers });
const logado = await casa.storageState();
const so = process.env.SO;

async function novoEvento(nome, mais = {}) {
  const { id } = await (await casa.request.post(url + "/api/eventos", { data: { nome, ...mais }, headers })).json();
  eventos.push(id);
  const { evento } = await (await casa.request.get(`${url}/api/eventos/${id}/estado`)).json();
  const pedidos = async () => (await (await casa.request.get(`${url}/api/eventos/${id}/estado`)).json()).fila;
  return { id, codigo: evento.codigo, pedidos };
}
async function celular(ev, nome, { mic = "ok" } = {}) {
  const x = await b.newContext({ ...devices["Pixel 7"], locale: "pt-BR" });
  await x.addInitScript((modo) => {
    if (modo === "sem-https") { Object.defineProperty(navigator, "mediaDevices", { value: undefined }); return; }
    let vezes = 0;
    navigator.mediaDevices.getUserMedia = async () => {
      if (modo === "negado-uma-vez" && !vezes++) throw new DOMException("", "NotAllowedError");
      const c = new AudioContext(), d = new MediaStreamAudioDestinationNode(c), o = new OscillatorNode(c, { frequency: 220 });
      o.connect(new GainNode(c, { gain: 0.3 })).connect(d);
      o.start();
      return d.stream;
    };
  }, mic);
  const p = await x.newPage();
  p.on("pageerror", (e) => erros.push(`${nome}: ${e.message}`));
  await p.goto(`${url}/e/${ev.codigo}`);
  await p.getByLabel(/Seu nome/).fill(nome);
  await p.keyboard.press("Enter");
  await p.getByLabel("Buscar música").waitFor();
  p.pedir = (musica) => x.request.post(`${url}/api/eventos/${ev.id}/pedidos`, { data: { musica: +musica, cantor: nome }, headers });
  return p;
}
async function palco(ev) {
  const x = await b.newContext({ viewport: { width: 1600, height: 900 }, locale: "pt-BR", storageState: logado });
  await x.addInitScript(() => {
    localStorage.setItem("cantoria-palco", JSON.stringify({ sozinho: false }));
    navigator.mediaDevices.getUserMedia = async () => { throw new DOMException("", "NotFoundError"); };
  });
  const p = await x.newPage();
  p.on("pageerror", (e) => erros.push(`palco: ${e.message}`));
  p.cantos = 0;
  if (process.env.VER) p.on("response", async (r) => { if (r.request().method() === "POST") console.log("tv", r.url().split("/").pop(), r.request().postData(), r.status()); });
  p.on("websocket", (w) => w.on("framereceived", (f) => { if (String(f.payload).includes('"canto"')) p.cantos++; }));
  await p.goto(`${url}/palco/${ev.id}`);
  await p.getByRole("button", { name: "Abrir palco" }).click();
  return p;
}
let passo = "";
const certo = (ok, o) => { if (!ok) throw new Error(o); };
const recebe = async (p, o) => { passo = o; const n = p.cantos; await p.waitForTimeout(1500); certo(p.cantos - n > 5, `${o}: chegaram ${p.cantos - n}`); };
const usar = (p) => p.getByRole("button", { name: /Usar celular/ });

const provas = {
  async "código, pedido com um toque, toque duplo e desfazer"() {
    const ev = await novoEvento("Prova 1"), x = await b.newContext({ ...devices["Pixel 7"], locale: "pt-BR" }), p = await x.newPage();
    p.on("pageerror", (e) => erros.push(e.message));
    await p.goto(url);
    await p.getByLabel("Código do evento").pressSequentially(ev.codigo.toLowerCase());
    await p.getByLabel(/Seu nome/).fill("Duda");
    await p.keyboard.press("Enter");
    const item = p.getByRole("button", { name: /Amanheceu/ });
    await item.dblclick();
    await p.getByText("na fila.").waitFor();
    certo((await ev.pedidos()).length === 1, "toque duplo pediu duas vezes");
    await p.getByRole("button", { name: "Desfazer" }).click();
    await p.waitForTimeout(500);
    certo((await ev.pedidos()).length === 0, "desfazer não tirou");
    await item.click();
    await p.getByRole("button", { name: /Lua Cheia/ }).first().click(); // sem esperar a primeira
    await p.waitForTimeout(700);
    certo((await ev.pedidos()).length === 2, "duas músicas seguidas");
    await p.getByRole("button", { name: /^Minhas/ }).click();
    await p.getByRole("button", { name: /Amanheceu/ }).click();
    await p.getByRole("dialog").getByRole("textbox").fill("Duda e Léo");
    await p.getByRole("button", { name: "Salvar nome" }).click();
    await p.waitForTimeout(500);
    certo((await ev.pedidos()).some((f) => f.cantor === "Duda e Léo"), "não trocou quem canta");
  },
  async "código errado explica e deixa corrigir"() {
    const p = await (await b.newContext({ ...devices["Pixel 7"] })).newPage();
    await p.goto(url);
    await p.getByLabel("Código do evento").pressSequentially("ZZZZZZ");
    await p.getByRole("alert").waitFor();
    return p.getByRole("alert").textContent();
  },
  async "internet cai na hora de pedir"() {
    const ev = await novoEvento("Prova 2"), p = await celular(ev, "Rui"), item = p.getByRole("button", { name: /Amanheceu/ });
    await item.waitFor();
    await p.context().setOffline(true);
    await item.click();
    const aviso = await p.locator(".recados .ruim").textContent();
    await p.context().setOffline(false);
    await p.waitForTimeout(300);
    await item.click();
    await p.getByText("na fila.").waitFor();
    certo((await ev.pedidos()).length === 1, "não entrou depois que voltou");
    return aviso;
  },
  async "busca do YouTube fora do ar"() {
    const p = await celular(await novoEvento("Prova 3"), "Cris");
    let cai = true;
    await p.route("**/api/youtube**", (r) => (cai ? r.fulfill({ status: 502, json: { detail: "O YouTube não respondeu." } }) : r.continue()));
    await p.getByLabel("Buscar música").fill("forró");
    await p.getByRole("button", { name: "Buscar de novo" }).waitFor();
    cai = false;
    await p.getByRole("button", { name: "Buscar de novo" }).click();
    await p.getByRole("button", { name: /Forró do Portão/ }).waitFor();
  },
  async "anfitrião acha no YouTube e guarda, pelo computador"() {
    const x = await b.newContext({ viewport: { width: 1280, height: 800 }, locale: "pt-BR", storageState: logado }), p = await x.newPage();
    p.on("pageerror", (e) => erros.push(e.message));
    const todas = async () => (await (await x.request.get(`${url}/api/musicas?limite=500`)).json()).musicas.filter((m) => m.video === "ddddddddddd");
    for (const m of await todas()) await x.request.delete(`${url}/api/musicas/${m.id}`, { headers: { origin: url } });
    await p.goto(url + "/musicas");
    await p.getByLabel("Buscar música").fill("lua cheia");
    const item = p.getByRole("button", { name: /KARAOKÊ/ });
    await item.waitFor();
    await p.mouse.move(5, 5);
    const antes = (await item.boundingBox()).y;
    await item.dblclick();
    await p.getByText("Música adicionada.").waitFor();
    await p.getByRole("button", { name: "Desfazer" }).hover(); // com o ponteiro em cima, o aviso espera
    await p.waitForTimeout(3500);
    certo((await todas()).length === 1, "não guardou uma vez só");
    certo((await item.boundingBox()).y === antes && (await item.innerText()).includes("Na biblioteca"), "a linha andou ou não marcou");
    await p.getByRole("button", { name: "Desfazer" }).click();
    await p.waitForTimeout(700);
    certo((await todas()).length === 0 && !(await item.innerText()).includes("Na biblioteca"), "desfazer");
    await p.getByLabel("Buscar música").fill("https://youtu.be/ddddddddddd");
    await item.waitFor();
    certo((await p.locator("main li").count()) === 1, "link colado na busca");
    await x.close();
  },
  async "limite de músicas por pessoa"() {
    const p = await celular(await novoEvento("Prova 4", { max_por_pessoa: 1 }), "Gil");
    await p.getByRole("button", { name: /Amanheceu/ }).click();
    await p.getByText("na fila.").waitFor();
    await p.getByRole("button", { name: /Lua Cheia/ }).first().click();
    return p.locator(".recados .ruim").textContent();
  },
  async "sem https explica o que fazer"() {
    const ev = await novoEvento("Prova 5"), p = await celular(ev, "Ivo", { mic: "sem-https" });
    await p.pedir(m1);
    await palco(ev);
    await usar(p).click();
    return p.getByRole("alert").textContent();
  },
  async "anfitrião pede por outra pessoa"() {
    const ev = await novoEvento("Prova 6"), p = await (await b.newContext({ ...devices["Pixel 7"], storageState: logado })).newPage();
    await p.goto(`${url}/cantar/${ev.id}`);
    await p.getByRole("button", { name: /Amanheceu/ }).click();
    await p.getByRole("dialog").getByRole("textbox").fill("Tia Lu");
    await p.keyboard.press("Enter");
    await p.waitForTimeout(700);
    certo((await ev.pedidos())[0]?.cantor === "Tia Lu", "pedido do anfitrião");
  },
  async "a lista não se mexe quando chega a vez"() {
    const ev = await novoEvento("Prova 8"), p = await celular(ev, "Noa");
    await p.pedir(m1);
    const item = p.locator(".tela").getByRole("button", { name: /Lua Cheia/ }).first();
    await item.waitFor();
    const antes = (await item.boundingBox()).y, tv = await palco(ev);
    await usar(p).waitFor();
    await tv.getByRole("button", { name: "Cantar agora" }).click();
    await p.getByText("É a sua vez").waitFor();
    const depois = (await item.boundingBox()).y;
    certo(antes === depois, `a lista andou ${depois - antes}px`);
  },
  async "fila só pelo teclado, copiar em http e aviso por cima da ficha"() {
    const ev = await novoEvento("Prova 9"), p = await (await b.newContext({ storageState: logado, viewport: { width: 1280, height: 800 } })).newPage();
    p.on("pageerror", (e) => erros.push(e.message));
    await p.addInitScript(() => Object.defineProperty(navigator, "clipboard", { value: undefined }));
    for (const [musica, cantor] of [[+m1, "Um"], [+m2, "Dois"]]) await casa.request.post(`${url}/api/eventos/${ev.id}/pedidos`, { data: { musica, cantor }, headers });
    await p.goto(`${url}/evento/${ev.id}`);
    await p.getByRole("button", { name: /^2 / }).focus();
    await p.keyboard.press("Enter");
    certo((await p.evaluate(() => document.activeElement.textContent)).includes("Cantar em seguida"), "o foco não entrou no menu");
    await p.keyboard.press("Enter");
    await p.waitForTimeout(500);
    certo((await ev.pedidos())[0].cantor === "Dois", "não passou para a frente");
    await p.getByRole("button", { name: /^1 / }).focus();
    await p.keyboard.press("Enter");
    await p.keyboard.press("Escape");
    certo(await p.evaluate(() => document.activeElement.getAttribute("aria-expanded") === "false"), "o foco não voltou para a linha");
    await p.getByRole("button", { name: "Copiar link" }).click();
    await p.getByRole("button", { name: "Link copiado" }).waitFor();
    await p.getByRole("button", { name: "Mudar regras" }).click();
    await p.getByLabel("Nome").fill("Prova 9b");
    await p.keyboard.press("Tab");
    const aviso = p.locator(".recados p");
    await aviso.waitFor();
    certo(await aviso.evaluate((e) => { const r = e.getBoundingClientRect(); return e.closest(":popover-open") && r.bottom <= innerHeight; }), "o aviso ficou atrás da ficha");
    await p.getByRole("button", { name: "Apagar evento" }).click();
    certo(await p.evaluate(() => document.activeElement.textContent === "Cancelar"), "apagar não ofereceu cancelar");
    await p.getByRole("button", { name: "Apagar evento" }).click();
    await p.waitForURL(url + "/");
  },
  async "microfone negado, rede caindo, página recarregada e a vez passando"() {
    const ev = await novoEvento("Prova 7"), ana = await celular(ev, "Ana", { mic: "negado-uma-vez" }), bia = await celular(ev, "Bia");
    await ana.pedir(m1);
    await bia.pedir(m2);
    const tv = await palco(ev);
    ana.setDefaultTimeout(12000);
    bia.setDefaultTimeout(12000);
    try {
    await usar(ana).click();
    await ana.getByRole("alert").waitFor();
    await ana.screenshot({ path: `${fotos}/mic-negado.png` });
    await usar(ana).click();
    await ana.getByText("Microfone pronto.").waitFor();
    await ana.screenshot({ path: `${fotos}/mic-pronto.png` });
    certo(!(await usar(bia).count()), "microfone oferecido para quem não é a próxima");
    await tv.getByRole("button", { name: "Cantar agora" }).click();
    await ana.getByText("Ouvindo você.").waitFor();
    await recebe(tv, "voz da Ana");
    // Bia já se prepara durante a música da Ana e não pode atrapalhar.
    await usar(bia).click();
    await bia.getByText("Microfone pronto.").waitFor();
    // rede do celular cai e volta
    await ana.context().setOffline(true);
    await ana.waitForTimeout(1200);
    await ana.context().setOffline(false);
    await ana.waitForTimeout(3000);
    await recebe(tv, "depois da queda");
    // celular recarregado no meio: já liberado, religa sozinho
    await ana.context().grantPermissions(["microphone"], { origin: url });
    await ana.reload();
    // a página nova nega a primeira tentativa de novo (é o navegador de mentira): basta um toque
    await usar(ana).click();
    await ana.getByText("Ouvindo você.").waitFor();
    await recebe(tv, "depois de recarregar");
    await bia.context().grantPermissions(["microphone"], { origin: url });
    await bia.reload();
    await bia.getByText("Microfone pronto.").waitFor();
    // a TV recarrega: a Ana não perde a vez
    await tv.reload();
    await tv.getByRole("button", { name: "Abrir palco" }).click();
    await tv.getByRole("button", { name: "Cantar agora" }).waitFor();
    certo((await ev.pedidos())[0].cantor === "Ana", "TV recarregada pulou a Ana");
    await tv.getByRole("button", { name: "Cantar agora" }).click();
    await ana.getByText("Ouvindo você.").waitFor();
    await recebe(tv, "depois de a TV recarregar");
    // passa a vez: Bia canta sem tocar em nada
    await tv.mouse.move(300, 300);
    await tv.getByRole("button", { name: /Encerrar e ir/ }).click();
    await ana.pedir(m1);
    await tv.getByRole("button", { name: "Cantar agora" }).click();
    await bia.getByText("Ouvindo você.").waitFor();
    await recebe(tv, "Bia sem tocar em nada");
    await ana.getByText("Microfone pronto.").waitFor(); // e a Ana, de novo a próxima, já está ligada
    } catch (e) {
      for (const [n, p] of [["ana", ana], ["bia", bia], ["tv", tv]]) await p.screenshot({ path: `${fotos}/falha-${n}.png` });
      throw e;
    }
  },
};
const r = await Promise.all(Object.entries(provas).filter(([n]) => !so || n.includes(so)).map(async ([nome, f]) => {
  try { const x = await f(); console.log("certo ", nome, x ? `→ ${x}` : ""); return true; } catch (e) { console.log("ERRADO", nome, "→", `depois de "${passo}": ${e.message.slice(0, 300)}`); return false; }
}));
if (erros.length) console.log("erros nas páginas:", erros.join("\n"));
for (const e of eventos) await casa.request.delete(`${url}/api/eventos/${e}`, { headers });
await b.close();
process.exit(r.every(Boolean) && !erros.length ? 0 : 1);
