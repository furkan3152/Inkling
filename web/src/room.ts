/** The night shift in the vault room, painted once, with a few things that move. */
import { box, disc, grain, line, lit, sprite, type Pen } from './paint';

export const TOOLS = ['decode_call', 'inspect_address', 'past_payments', 'simulate'] as const;
export type Tool = (typeof TOOLS)[number];

export interface Mood {
  /** seconds since the page opened */
  now: number;
  /** how far each lever is pulled, 0 to 1 */
  levers: Record<Tool, number>;
  /** what the signer is doing */
  signer: 'wait' | 'think' | 'sign' | 'refuse';
  /** how full the vault is, 0 to 1 */
  gold: number;
  /** how far the vault door stands open, 0 to 1 */
  door: number;
  calm: boolean;
}

export interface Plan { w: number; h: number; desk: number; window: [number, number]; vault: [number, number]; signer: [number, number]; box: [number, number]; lamp: [number, number]; clock: [number, number] }

export const WIDE: Plan = { w: 480, h: 270, desk: 168, window: [18, 14], vault: [404, 82], signer: [66, 120], box: [16, 190], lamp: [122, 168], clock: [424, 178] };
export const TALL: Plan = { w: 240, h: 156, desk: 112, window: [10, 8], vault: [192, 58], signer: [92, 66], box: [44, 116], lamp: [20, 112], clock: [-90, 0] };

const BRICK = ['#4a3350', '#523a56', '#45304c', '#573d58', '#4e3552'];
const WOOD = ['#7c4a2d', '#85512f', '#74442a', '#8b5733', '#6d3f28'];

export function paintRoom(plan: Plan): HTMLCanvasElement {
  const sheet = document.createElement('canvas');
  sheet.width = plan.w;
  sheet.height = plan.h;
  const pen = sheet.getContext('2d')!;
  wall(pen, plan);
  windowFrame(pen, plan);
  if (plan.clock[0] > 0) pipes(pen, plan);
  vaultFrame(pen, plan);
  desk(pen, plan);
  lamp(pen, plan);
  light(pen, plan);
  return sheet;
}

function wall(pen: Pen, { w, desk }: Plan): void {
  const next = grain(7);
  box(pen, 0, 0, w, desk, '#33233c');
  for (let row = 0, y = 0; y < desk; y += 8, row++) {
    for (let x = row % 2 ? -9 : 0; x < w; x += 18) {
      const ink = BRICK[Math.floor(next() * BRICK.length)]!;
      box(pen, x, y, 17, 7, ink);
      box(pen, x, y, 17, 1, '#64486a');
      box(pen, x, y + 6, 17, 1, '#3b2843');
      box(pen, x + 16, y + 1, 1, 6, '#3b2843');
      for (let i = 0; i < 4; i++) box(pen, x + next() * 16, y + 1 + next() * 5, 1, 1, next() > 0.5 ? '#5f4465' : '#3f2b47');
      if (next() > 0.94) { line(pen, x + 5, y + 1, x + 8, y + 5, '#2f2038'); }
    }
  }
  box(pen, 0, desk - 13, w, 13, '#5d3a33');
  for (let x = 0; x < w; x += 24) { box(pen, x, desk - 13, 1, 13, '#3f2629'); box(pen, x + 4, desk - 10, 16, 8, '#6a4438'); box(pen, x + 4, desk - 10, 16, 1, '#83574a'); }
  box(pen, 0, desk - 14, w, 1, '#8a5f4d');
}

function windowFrame(pen: Pen, { window: [x, y] }: Plan): void {
  box(pen, x - 4, y - 4, 84, 66, '#3a2430');
  box(pen, x - 3, y - 3, 82, 64, '#8f6140');
  box(pen, x - 3, y - 3, 82, 1, '#c08a55');
  box(pen, x - 1, y - 1, 78, 60, '#4b2f2c');
  box(pen, x - 6, y + 60, 88, 4, '#a06c45');
  box(pen, x - 6, y + 60, 88, 1, '#d19a60');
  box(pen, x - 6, y + 64, 88, 1, '#2f1d29');
  plant(pen, x + 58, y + 60);
}

function plant(pen: Pen, x: number, y: number): void {
  sprite(pen, ['...g....g..', '.g.gg..gg.g', '.ggGg.ggGg.', '..gGGgGGg..', '...gGGGg...', '....gGg....', '...ttttt...', '...TtttT...', '....ttt....'], { g: '#5da06a', G: '#33704f', t: '#c9704a', T: '#9c4d38' }, x, y - 9);
}

function pipes(pen: Pen, { w }: Plan): void {
  box(pen, 112, 6, w - 112, 5, '#8c6b3e');
  box(pen, 112, 6, w - 112, 1, '#d8ad63');
  box(pen, 112, 10, w - 112, 1, '#4d3529');
  for (const x of [130, 226, 330]) { box(pen, x, 4, 4, 9, '#a67f49'); box(pen, x, 4, 1, 9, '#e0b86f'); box(pen, x + 3, 4, 1, 9, '#5d4330'); }
}

function vaultFrame(pen: Pen, { vault: [x, y] }: Plan): void {
  disc(pen, x, y, 47, '#241a2e');
  disc(pen, x, y, 45, '#59636f');
  disc(pen, x - 1, y - 1, 43, '#8c97a0');
  disc(pen, x, y, 40, '#46505d');
  for (let i = 0; i < 16; i++) {
    const a = (i / 16) * Math.PI * 2;
    disc(pen, x + Math.cos(a) * 42.5, y + Math.sin(a) * 42.5, 1, '#cfd6d6');
  }
}

function desk(pen: Pen, { w, h, desk: top }: Plan): void {
  const next = grain(21);
  box(pen, 0, top, w, h - top, '#7c4a2d');
  for (let y = top + 3; y < h; y += 13) {
    const ink = WOOD[Math.floor(next() * WOOD.length)]!;
    box(pen, 0, y, w, 13, ink);
    for (let i = 0; i < w / 5; i++) box(pen, next() * w, y + 1 + next() * 11, 5 + next() * 26, 1, next() > 0.5 ? '#91603a' : '#653a25');
    box(pen, 0, y + 12, w, 1, '#4f2c20');
    box(pen, 0, y, w, 1, '#9b683f');
    if (next() > 0.3) { const kx = next() * w; disc(pen, kx, y + 6, 2, '#5b3422'); box(pen, kx - 5, y + 6, 11, 1, '#5b3422'); }
  }
  box(pen, 0, top, w, 3, '#b67c4a');
  box(pen, 0, top, w, 1, '#e0a765');
}

function lamp(pen: Pen, { lamp: [x, y] }: Plan): void {
  box(pen, x - 9, y - 1, 19, 4, '#6d4a26'); box(pen, x - 9, y - 1, 19, 1, '#e3b45c');
  box(pen, x - 1, y - 36, 3, 36, '#a97b36'); box(pen, x - 1, y - 36, 1, 36, '#e3b45c');
  for (let i = 0; i < 11; i++) box(pen, x - 5 - i * 0.7, y - 48 + i, 11 + i * 1.4, 1, i < 1 ? '#8fd0a8' : i < 9 ? '#2f8262' : '#1f5a4a');
  box(pen, x - 12, y - 37, 25, 2, '#ffe9a6');
}

/** Warm dithered light under the lamp, cool light from the window, dark corners. */
function light(pen: Pen, { w, h, lamp: [lx, ly], window: [wx, wy] }: Plan): void {
  const picture = pen.getImageData(0, 0, w, h);
  const { data } = picture;
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4;
      const warm = Math.max(0, 1 - Math.hypot((x - lx) / 1.5, y - (ly - 22)) / 84);
      const cool = Math.max(0, 0.6 - Math.hypot(x - wx - 38, (y - wy - 30) * 1.2) / 100);
      const dark = Math.min(1, Math.max(0, Math.hypot((x - w / 2) / (w / 2), (y - h / 2) / (h / 2)) - 0.72) * 1.3);
      if (lit(x, y, warm)) { data[i]! = Math.min(255, data[i]! * 1.28 + 14); data[i + 1]! = Math.min(255, data[i + 1]! * 1.2 + 7); data[i + 2]! *= 0.95; }
      if (lit(x, y, cool)) { data[i]! *= 0.93; data[i + 1]! = Math.min(255, data[i + 1]! * 1.06 + 5); data[i + 2]! = Math.min(255, data[i + 2]! * 1.14 + 10); }
      if (lit(x, y, dark)) { data[i]! *= 0.72; data[i + 1]! *= 0.7; data[i + 2]! *= 0.78; }
    }
  }
  pen.putImageData(picture, 0, 0);
}

/** Everything that moves. */
export function paintLife(pen: Pen, plan: Plan, mood: Mood): void {
  night(pen, plan, mood);
  vault(pen, plan, mood);
  signer(pen, plan, mood);
  levers(pen, plan, mood);
  if (plan.clock[0] > 0) mug(pen, plan, mood);
}

const TOWN = (() => { const next = grain(3); return Array.from({ length: 13 }, (_, i) => ({ x: i * 6, h: 12 + Math.floor(next() * 24), lamps: Array.from({ length: 14 }, () => next()) })); })();

function night(pen: Pen, { window: [x, y] }: Plan, { now, calm }: Mood): void {
  for (let j = 0; j < 58; j++) box(pen, x, y + j, 76, 1, j < 16 ? '#16304a' : j < 30 ? '#1d4159' : j < 42 ? '#2b5a69' : '#43747a');
  disc(pen, x + 58, y + 13, 6, '#f3e2b2'); disc(pen, x + 60, y + 11, 5, '#16304a');
  for (const b of TOWN) {
    box(pen, x + b.x, y + 58 - b.h, 5.5, b.h, '#122236');
    b.lamps.forEach((v, i) => { const ly = y + 60 - b.h + Math.floor(i / 2) * 4; if (v > 0.55 && ly < y + 56) box(pen, x + b.x + 1 + (i % 2) * 2, ly, 1, 2, v > 0.8 ? '#ffd97a' : '#c98d4e'); });
  }
  const t = calm ? 0 : now;
  for (let i = 0; i < 34; i++) {
    const rx = (i * 29 + 7) % 76; const ry = (i * 17 + t * 70 * (1 + (i % 3) * 0.25)) % 60;
    if (ry < 55) { box(pen, x + rx, y + ry, 1, 3, i % 3 ? '#6f9fb0' : '#a8cbd1'); }
  }
  box(pen, x + 37, y, 2, 58, '#8f6140'); box(pen, x, y + 27, 76, 2, '#8f6140'); box(pen, x, y + 27, 76, 1, '#c08a55');
}

function vault(pen: Pen, { vault: [x, y] }: Plan, { door, gold, now, calm }: Mood): void {
  disc(pen, x, y, 38, '#17111f');
  if (door > 0) {
    for (let j = -36; j <= 36; j++) { const half = Math.floor(Math.sqrt(36 * 36 - j * j)); if (j % 7 === 0) box(pen, x - half, y + j, half * 2, 1, '#231a2f'); }
    const top = 34 - Math.round(gold * 52);
    const next = grain(11);
    for (let j = 34; j > top; j -= 3) {
      const half = Math.floor(Math.sqrt(Math.max(0, 36 * 36 - j * j))) - 1;
      for (let i = -half + (j % 2 ? 2 : 0); i < half - 4; i += 6) {
        const shine = next();
        box(pen, x + i, y + j, 5, 2, shine > 0.7 ? '#ffd766' : '#dba23c'); box(pen, x + i, y + j + 1, 5, 1, '#9a6526');
        if (!calm && Math.sin(now * 3 + i * 5 + j) > 0.985) box(pen, x + i + 1, y + j, 1, 1, '#fffbe0');
      }
    }
  }
  const shift = Math.round(door * 74);
  if (shift < 74) {
    for (let j = -36; j <= 36; j++) {
      const half = Math.floor(Math.sqrt(36 * 36 - j * j));
      const from = Math.max(-half, -half + shift);
      if (from >= half) continue;
      box(pen, x + from, y + j, half - from, 1, j < -22 ? '#a9b4b8' : j < 6 ? '#87939c' : j < 24 ? '#6d7985' : '#56616e');
    }
    const c = x + shift;
    if (c - 14 < x + 30) {
      const clip = (px: number) => px < x + 34;
      for (let i = 0; i < 8; i++) { const a = (i / 8) * Math.PI * 2 + door * 5; const bx = c + Math.cos(a) * 26; if (clip(bx)) disc(pen, bx, y + Math.sin(a) * 26, 2, '#46505d'); }
      if (clip(c + 12)) {
        disc(pen, c, y, 13, '#46505d'); disc(pen, c, y, 11, '#b98a3c'); disc(pen, c, y, 8, '#56616e');
        for (let i = 0; i < 3; i++) { const a = (i / 3) * Math.PI * 2 + door * 9 + 0.5; line(pen, c, y, c + Math.cos(a) * 16, y + Math.sin(a) * 16, '#e3b45c', 2); disc(pen, c + Math.cos(a) * 17, y + Math.sin(a) * 17, 2, '#ffe2a0'); }
        disc(pen, c, y, 3, '#ffe2a0');
      }
    }
  }
}

function signer(pen: Pen, { signer: [x, y], desk }: Plan, { now, signer, calm }: Mood): void {
  const bob = calm ? 0 : Math.round(Math.sin(now * 2) * 0.8);
  const top = y - 26 + bob;
  // chair
  box(pen, x - 20, y - 4, 41, desk - y + 4, '#3a2230'); box(pen, x - 18, y - 2, 37, desk - y + 2, '#6b2f3a'); box(pen, x - 18, y - 2, 37, 1, '#9b4a4e');
  // body with a waistcoat
  box(pen, x - 13, y + 4 + bob, 27, desk - y - 4 - bob, '#2c3b52'); box(pen, x - 13, y + 4 + bob, 27, 1, '#5b7694');
  box(pen, x - 4, y + 4 + bob, 9, desk - y - 4 - bob, '#e9ddc3');
  sprite(pen, ['r.r.r', 'rrRrr', 'r.r.r'], { r: '#d9573f', R: '#8e2f2c' }, x - 2, y + 6 + bob);
  // head
  box(pen, x - 3, y + bob, 7, 4, '#66727e');
  box(pen, x - 17, top, 35, 26, '#2a3240'); box(pen, x - 16, top + 1, 33, 24, '#b9c3c4'); box(pen, x - 16, top + 1, 33, 2, '#e6ecea'); box(pen, x - 16, top + 22, 33, 3, '#87939c');
  box(pen, x - 13, top + 5, 27, 14, '#12202c'); box(pen, x - 13, top + 5, 27, 1, '#0a141d');
  box(pen, x - 20, top + 9, 3, 8, '#87939c'); box(pen, x + 18, top + 9, 3, 8, '#87939c');
  box(pen, x, top - 7, 1, 7, '#66727e'); disc(pen, x, top - 8, 2, signer === 'refuse' ? '#ff6a52' : signer === 'think' && Math.sin(now * 9) > 0 ? '#ffd766' : '#8fd0a8');
  // face
  const ink = signer === 'refuse' ? '#ff8d6b' : '#8df0c9';
  const blink = !calm && now % 4 > 3.85;
  const look = signer === 'think' && !calm ? Math.round(Math.sin(now * 2.4) * 3) : 0;
  for (const side of [-7, 5]) box(pen, x + side + look, top + (blink ? 11 : 8), 4, blink ? 1 : 6, ink);
  if (signer === 'sign') sprite(pen, ['s...s', '.sss.'], { s: ink }, x - 2, top + 15);
  else if (signer === 'refuse') box(pen, x - 2, top + 16, 5, 1, ink);
  else box(pen, x - 1, top + 16, 3, 1, ink);
}

function levers(pen: Pen, { box: [x, y] }: Plan, { levers: pulled, now, calm }: Mood): void {
  box(pen, x - 3, y + 34, 160 - 10, 3, '#3f2419');
  box(pen, x - 2, y, 148, 35, '#2f1f2b'); box(pen, x, y + 1, 144, 32, '#a3793a'); box(pen, x, y + 1, 144, 1, '#f0c877'); box(pen, x, y + 30, 144, 3, '#6f4c27');
  TOOLS.forEach((tool, i) => {
    const cx = x + 18 + i * 36; const amount = pulled[tool];
    box(pen, cx - 14, y + 4, 29, 25, '#8a6330'); box(pen, cx - 14, y + 4, 29, 1, '#5b3f22');
    box(pen, cx - 2, y + 7, 5, 17, '#1d1420');
    const ky = y + 8 + Math.round(amount * 13);
    line(pen, cx, y + 15, cx, ky, '#cfd6d6', 1); disc(pen, cx, ky, 3, amount > 0.5 ? '#ff7a4f' : '#c2423a'); box(pen, cx - 1, ky - 2, 1, 1, '#ffd9c2');
    disc(pen, cx + 9, y + 9, 2, amount > 0.5 ? '#ffe27a' : '#3b2a22');
    if (amount > 0.5 && !calm && Math.sin(now * 8) > 0) box(pen, cx + 8, y + 8, 1, 1, '#fffbe0');
  });
}

function mug(pen: Pen, { clock: [x, y] }: Plan, { now, calm }: Mood): void {
  box(pen, x + 12, y + 3, 4, 8, '#e9ddc3'); box(pen, x + 12, y + 5, 2, 4, '#7c4a2d');
  box(pen, x, y, 13, 14, '#e9ddc3'); box(pen, x, y, 13, 2, '#4a2c22'); box(pen, x, y + 12, 13, 2, '#b9a88c'); box(pen, x + 2, y + 6, 9, 3, '#3f7f8a');
  if (calm) return;
  for (let i = 0; i < 7; i++) { const h = (now * 7 + i * 3) % 21; box(pen, x + 5 + Math.sin(h * 0.5 + i) * 2, y - 2 - h, 1, 1, h < 12 ? '#d8c9d0' : '#8b7590'); }
}
