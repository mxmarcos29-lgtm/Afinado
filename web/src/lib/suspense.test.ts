import { describe, expect, it } from "vitest";
import { suspense } from "./suspense";

describe("suspense da nota", () => {
  it.each([0, 3.2, 8, 50, 77.7, 92, 97.3, 100])("sobe e desce e para em %f", (nota) => {
    for (const s of [0, 0.3, 0.7, 0.999]) {
      const x = suspense(nota, () => s);
      const v = Array.from({ length: Math.ceil(x.ms / 16) + 1 }, (_, i) => x.em(i * 16));
      expect(v[0]).toBe(0);
      expect(v.at(-1)).toBe(nota);
      expect(x.em(x.ms + 5000)).toBe(nota);
      expect(Math.min(...v)).toBeGreaterThanOrEqual(0);
      expect(Math.max(...v)).toBeLessThanOrEqual(100);
      let viradas = 0, ia = 0;
      for (let i = 1; i < v.length; i++) {
        const d = Math.sign(v[i]! - v[i - 1]!);
        if (d && d !== ia) { viradas++; ia = d; }
        expect(Math.abs(v[i]! - v[i - 1]!)).toBeLessThan(4); // desliza, não pula
      }
      expect(viradas).toBeGreaterThanOrEqual(5);
      expect(Math.abs(x.em(x.ms - 950) - nota)).toBeGreaterThan(4); // o fim só aparece no fim
      expect(x.ms).toBeLessThan(7000);
    }
  });
});
