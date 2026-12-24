import places from './places.json';

export const TOOLS = ['decode_call', 'inspect_address', 'past_payments', 'simulate'] as const;
export type Tool = (typeof TOOLS)[number];
export type Pose = 'wait' | 'think' | 'sign' | 'refuse';
export type Truth = 'theft' | 'harmless';
type View = 'wide' | 'tall';

const FILE: Record<Tool, 'decode' | 'look' | 'history' | 'simulate'> = { decode_call: 'decode', inspect_address: 'look', past_payments: 'history', simulate: 'simulate' };
const SIZE = { wide: [480, 270], tall: [240, 280] } as const;

/** Plays the drawn pictures of the room and the small things that move in it. */
export class Room {
  view: View = 'wide';
  private pictures = new Map<string, Promise<HTMLImageElement | undefined>>();
  private shown?: HTMLImageElement;
  private dim?: HTMLImageElement;
  private pose: Pose = 'wait';
  private truth?: Truth;
  private turn = 0;
  private pen: CanvasRenderingContext2D;
  private town?: { of: HTMLImageElement; dots: Uint8ClampedArray };

  constructor(private canvas: HTMLCanvasElement, private calm: boolean) {
    this.pen = canvas.getContext('2d')!;
  }

  get size() { return SIZE[this.view]; }

  spot(tool: Tool): readonly number[] { return places[this.view].wait[FILE[tool]]; }

  setView(view: View): void {
    this.view = view;
    [this.canvas.width, this.canvas.height] = SIZE[view];
    this.pictures.clear();
    void this.show(this.pose, { truth: this.truth });
    for (const pose of ['wait', 'think'] as const) for (const tool of TOOLS) void this.picture(`${pose}+${FILE[tool]}`);
    for (const pose of ['think', 'sign', 'refuse']) void this.picture(pose);
  }

  /** Nothing instead of an error: the game goes on when a picture is missing. */
  private picture(name: string): Promise<HTMLImageElement | undefined> {
    let found = this.pictures.get(name);
    if (!found) {
      const image = new Image();
      image.src = `${import.meta.env.BASE_URL}room/${this.view}-${name}.png`;
      found = image.decode().then(() => image, () => { this.pictures.delete(name); return undefined; });
      this.pictures.set(name, found);
    }
    return found;
  }

  /** The vault opens in steps the first time its truth is told. */
  async show(pose: Pose, { tool, truth, open = false }: { tool?: Tool; truth?: Truth; open?: boolean } = {}): Promise<void> {
    const mine = ++this.turn;
    this.pose = pose;
    this.truth = truth;
    const name = tool ? `${pose}+${FILE[tool]}` : truth ? `${pose}-${truth}` : pose;
    const steps = open && !this.calm ? [1, 2, 3].map((step) => `${name}-${step}`) : [];
    const [last, dim, ...frames] = await Promise.all([this.picture(name), truth === 'theft' ? this.picture(`${name}-dim`) : undefined, ...steps.map((step) => this.picture(step))]);
    for (const frame of frames) {
      if (mine !== this.turn) return;
      if (!frame) continue;
      this.shown = frame;
      this.dim = undefined;
      await new Promise((done) => setTimeout(done, 190));
    }
    if (mine !== this.turn) return;
    this.shown = last ?? this.shown;
    this.dim = last && dim;
  }

  draw(now: number): void {
    if (!this.shown) return;
    const { pen, calm } = this;
    const [w, h] = this.size;
    pen.drawImage(!calm && this.dim && now % 1.6 > 0.95 ? this.dim : this.shown, 0, 0);
    if (calm) return;
    const at = places[this.view][this.pose];
    if (now % 4.7 < 0.13) {
      pen.fillStyle = '#060d12';
      for (const [x, y, wide, high] of [at['left eye'], at['right eye']] as number[][]) pen.fillRect(x! - 1, y!, wide! + 2, high! - 1);
    }
    // dust in the lamplight
    const [lx, ly] = this.view === 'wide' ? [20, 175] : [6, 160];
    for (let i = 0; i < 22; i++) {
      const life = (now * (0.03 + (i % 5) * 0.008) + i * 0.137) % 1;
      const x = lx + ((i * 53) % 110) - 20 + Math.sin(now * 0.5 + i) * 5;
      const y = ly + 34 - life * 78 + ((i * 29) % 30);
      if (x < 0 || y > h * 0.86 || Math.sin(life * Math.PI) < ((i * 7) % 10) / 14) continue;
      pen.fillStyle = i % 3 ? '#f6d9a4' : '#d08848';
      pen.fillRect(Math.round(x), Math.round(y), 1, 1);
    }
    // people go to bed in the town
    const [wx, wy, ww, wh] = this.view === 'wide' ? [22, 62, 66, 32] : [4, 72, 48, 38];
    const town = this.townOf(this.shown, wx, wy, ww, wh);
    for (let i = 0; i < 6; i++) {
      const beat = Math.floor(now / 2.3 + i * 0.41);
      const dx = (beat * 37 + i * 71) % ww, dy = (beat * 23 + i * 31) % wh;
      const x = wx + dx, y = wy + dy;
      const r = town[(dy * ww + dx) * 4], b = town[(dy * ww + dx) * 4 + 2];
      if (r! > 200 && b! < 190) { pen.fillStyle = '#13204a'; pen.fillRect(x - 1, y - 1, 3, 3); }
    }
    if (this.truth === 'harmless') this.sparkle(now, w);
  }

  /** The colours of the town, read once per picture: reading back from the screen in every frame stalls phones. */
  private townOf(of: HTMLImageElement, x: number, y: number, w: number, h: number): Uint8ClampedArray {
    if (this.town?.of !== of) {
      const pen = Object.assign(document.createElement('canvas'), { width: w, height: h }).getContext('2d', { willReadFrequently: true })!;
      pen.drawImage(of, -x, -y);
      this.town = { of, dots: pen.getImageData(0, 0, w, h).data };
    }
    return this.town.dots;
  }

  private sparkle(now: number, w: number): void {
    const [x0, y0, wide, high] = w === 480 ? [136, 4, 98, 66] : [78, 46, 80, 50];
    for (let i = 0; i < 4; i++) {
      const beat = Math.floor(now * 1.4 + i * 0.27), step = (now * 1.4 + i * 0.27) % 1;
      if (step > 0.4) continue;
      const x = x0 + ((beat * 43 + i * 29) % wide), y = y0 + ((beat * 31 + i * 17) % high);
      this.pen.fillStyle = '#fff3bc';
      this.pen.fillRect(x, y, 1, 1);
      if (step > 0.12 && step < 0.28) { this.pen.fillRect(x - 1, y, 3, 1); this.pen.fillRect(x, y - 1, 1, 3); }
    }
  }
}
