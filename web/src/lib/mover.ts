import { cubicOut } from "svelte/easing";
import { prefersReducedMotion } from "svelte/motion";

/** Linha que sai da lista: primeiro some, e as outras ocupam o lugar. Respeita "reduzir movimento". */
export const saindo = () => ({ duration: prefersReducedMotion.current ? 0 : 160 });
export const andando = () => ({ duration: prefersReducedMotion.current ? 0 : 240, easing: cubicOut });
