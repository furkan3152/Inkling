/** Small drawings made of characters: # cream, + shade, anything else is empty. */
const ICONS = {
  sign: ['.........##.', '........####', '.......####+', '......####+.', '.....####+..', '....####+...', '...####+....', '..#+##+.....', '..##++......', '.##+........', '............', '############'],
  refuse: ['...#.#.#....', '...#.#.#.#..', '...#.#.#.#..', '...#.#.#.#..', '...#.#.#.#..', '#..#######..', '##.#######..', '.#########..', '..########..', '...#######..', '....#####+..', '....#####+..'],
  next: ['............', '.....##.....', '.....###....', '.....####...', '##########..', '###########.', '##########+.', '.....####+..', '.....###+...', '.....##+....', '............', '............'],
  decode_call: ['............', '.##########.', '.#........#.', '.#.#.#.#.##.', '.#........#.', '.##########.', '############', '#.#.#.#.#.##', '############', '##.#.#.#.#.#', '############', '............'],
  inspect_address: ['...####.....', '..#....#....', '.#......#...', '.#......#...', '.#......#...', '.#......#...', '..#....#....', '...#####....', '.......###..', '........###.', '.........###', '..........#.'],
  past_payments: ['............', '.##########.', '.#+########.', '.#+#.....##.', '.#+########.', '.#+#....###.', '.#+########.', '.#+########.', '.#+########.', '.##++++++++.', '..#########.', '............'],
  simulate: ['....####....', '..##....##..', '.#...##...#.', '.#..####..#.', '#..##..##..#', '#..##..##..#', '#...####...#', '#....##....#', '############', '.##########.', '############', '............'],
} as const;
export type Icon = keyof typeof ICONS;

export function icon(name: Icon, light = '#f6e7c4', shade = '#c79a62'): HTMLCanvasElement {
  const rows = ICONS[name];
  const canvas = Object.assign(document.createElement('canvas'), { width: 12, height: 12, className: 'icon' });
  const pen = canvas.getContext('2d')!;
  rows.forEach((row, y) => [...row].forEach((dot, x) => {
    if (dot === '.') return;
    pen.fillStyle = dot === '#' ? light : shade;
    pen.fillRect(x, y, 1, 1);
  }));
  canvas.setAttribute('aria-hidden', 'true');
  return canvas;
}

/** Letters drawn on the coarse grid of the room. The words stay in the page for screen readers. */
export function big(tag: 'h1' | 'p' | 'span', text: string, { size = 19, ink = '#3a1512', light = '#5a211b', className = '', dot = 2 } = {}): HTMLElement {
  const holder = Object.assign(document.createElement(tag), { className: `big ${className}` });
  const words = Object.assign(document.createElement('span'), { className: 'words', textContent: text });
  holder.append(words);
  for (const line of text.split('\n')) {
    const canvas = document.createElement('canvas');
    const pen = canvas.getContext('2d', { willReadFrequently: true })!;
    const font = `800 ${size}px Bitter`;
    pen.font = font;
    canvas.width = Math.ceil(pen.measureText(line).width) + 2;
    canvas.height = Math.ceil(size * 1.12);
    pen.font = font;
    pen.fillText(line, 1, Math.round(size * 0.88));
    const image = pen.getImageData(0, 0, canvas.width, canvas.height);
    const inks = [ink, light].map((hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)));
    for (let i = 0; i < image.data.length; i += 4) {
      const y = Math.floor(i / 4 / canvas.width), x = (i / 4) % canvas.width;
      const on = image.data[i + 3]! > 118;
      // the lower half is a little darker, in a checker
      const pick = inks[y > size * 0.62 || (y > size * 0.46 && (x + y) % 2) ? 0 : 1]!;
      image.data.set(on ? [...pick, 255] : [0, 0, 0, 0], i);
    }
    pen.putImageData(image, 0, 0);
    canvas.style.setProperty('--w', String(canvas.width * dot));
    canvas.setAttribute('aria-hidden', 'true');
    holder.append(canvas);
  }
  return holder;
}
