/** Small pixel brushes shared by the whole room. */
export type Ink = string;
export type Pen = CanvasRenderingContext2D;

/** The same grain on every visit. */
export function grain(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), a | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function box(pen: Pen, x: number, y: number, w: number, h: number, ink: Ink): void {
  pen.fillStyle = ink;
  pen.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h));
}

export function disc(pen: Pen, cx: number, cy: number, r: number, ink: Ink): void {
  pen.fillStyle = ink;
  for (let y = -r; y <= r; y++) {
    const half = Math.floor(Math.sqrt(r * r + r * 0.8 - y * y) || 0);
    pen.fillRect(Math.round(cx - half), Math.round(cy + y), half * 2 + 1, 1);
  }
}

export function line(pen: Pen, x0: number, y0: number, x1: number, y1: number, ink: Ink, thick = 1): void {
  const steps = Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0), 1);
  for (let i = 0; i <= steps; i++) box(pen, x0 + ((x1 - x0) * i) / steps, y0 + ((y1 - y0) * i) / steps, thick, thick, ink);
}

/** A picture from letters: one letter, one pixel. */
export function sprite(pen: Pen, rows: string[], inks: Record<string, Ink>, x: number, y: number): void {
  rows.forEach((row, j) => {
    for (let i = 0; i < row.length; i++) {
      const ink = inks[row[i]!];
      if (ink) box(pen, x + i, y + j, 1, 1, ink);
    }
  });
}

const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];

/** Is this pixel lit when the light is `amount` (0 to 1) strong? Gives the soft edge of 16-bit light. */
export const lit = (x: number, y: number, amount: number): boolean => amount * 16 > BAYER[(y & 3) * 4 + (x & 3)]! + 0.5;
