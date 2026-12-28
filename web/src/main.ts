import "@fontsource-variable/bricolage-grotesque";
import "@fontsource-variable/figtree";
import "./estilo.css";
import { mount } from "svelte";
import App from "./App.svelte";

// Capa que não carrega some e deixa o fundo escuro, sem o ícone de imagem quebrada.
addEventListener("error", (e) => { if (e.target instanceof HTMLImageElement) e.target.style.visibility = "hidden"; }, true);
addEventListener("load", (e) => { if (e.target instanceof HTMLImageElement) e.target.style.visibility = ""; }, true);

mount(App, { target: document.getElementById("app")! });
