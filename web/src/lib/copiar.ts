/** Copia um texto. Em http, dentro de casa, o navegador só deixa do jeito antigo. */
export async function copiarTexto(texto: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(texto);
    return true;
  } catch {
    const t = document.createElement("textarea");
    t.value = texto;
    document.body.append(t);
    t.select();
    const deu = document.execCommand("copy");
    t.remove();
    return deu;
  }
}
