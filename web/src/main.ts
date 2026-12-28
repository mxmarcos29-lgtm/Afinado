import "@fontsource-variable/host-grotesk";
import "./estilo.css";
import { mount } from "svelte";
import App from "./App.svelte";

// Capa que não carrega some e deixa o fundo escuro, sem o ícone de imagem quebrada.
addEventListener("error", (e) => { if (e.target instanceof HTMLImageElement) e.target.style.visibility = "hidden"; }, true);
addEventListener("load", (e) => { if (e.target instanceof HTMLImageElement) e.target.style.visibility = ""; }, true);

// Acompanha o tema do aparelho. O palco é sempre escuro.
const escuro = matchMedia("(prefers-color-scheme: dark)");
const tema = () => document.documentElement.classList.toggle("noite", escuro.matches);
tema();
escuro.addEventListener("change", tema);

mount(App, { target: document.getElementById("app")! });
