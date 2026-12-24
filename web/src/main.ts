import '@fontsource/barlow/500.css';
import '@fontsource/barlow/600.css';
import '@fontsource/barlow/700.css';
import '@fontsource/bitter/800.css';
import './style.css';
import { loadBook, type Book, type Round, type Run, type Verdict } from './data';
import { big, icon, type Icon } from './pixels';
import { Room, TOOLS, type Tool } from './room';

const NAMES: Record<Tool, string> = { decode_call: 'Decode', inspect_address: 'Look up', past_payments: 'History', simulate: 'Simulate' };
const RED = { ink: '#7a1720', light: '#b3252c' };
const GREEN = { ink: '#134a35', light: '#1f7049' };
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const paper = $('paper');
const room = new Room($<HTMLCanvasElement>('scene'), calm);

let book: Book;
let at = 0;
let looked: Tool[] = [];
const score: { you: boolean; first: boolean; last: boolean }[] = [];
let turn = 0;
let started = false;

type Child = Node | string | false | null | undefined;
function make<K extends keyof HTMLElementTagNameMap>(tag: K, props: Partial<HTMLElementTagNameMap[K]> = {}, ...children: Child[]): HTMLElementTagNameMap[K] {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((child): child is Node | string => Boolean(child)));
  return node;
}
const short = (address: string) => `${address.slice(0, 6)}…${address.slice(-4)}`;
const wait = (ms: number) => new Promise((done) => setTimeout(done, calm ? Math.min(ms, 60) : ms));
const rule = () => make('hr');
const button = (kind: string, name: Icon, label: string, onclick: () => void) => make('button', { type: 'button', className: kind, onclick }, icon(name), make('span', {}, label));

/* ---------- the room ---------- */

/** The picture always fills its place. Beside the ticket on a wide screen, above it on a phone. */
function fit(): void {
  const { innerWidth: w, innerHeight: h } = window;
  const stacked = w < h || w <= 640;
  const view = stacked || w / h < 1.5 ? 'tall' : 'wide';
  document.body.classList.toggle('stacked', stacked);
  document.body.classList.toggle('narrow', !stacked && view === 'tall');
  if (room.view !== view || !$<HTMLCanvasElement>('scene').style.width) room.setView(view);
  const [pw, ph] = room.size;
  const ticket = $('ticket').offsetWidth;
  const free = stacked ? { w, h: Math.min(w * (ph / pw), Math.max(h * 0.47, 300)) } : { w: view === 'tall' ? w - ticket + 14 : w, h };
  let scale = Math.max(free.w / pw, free.h / ph);
  // whole pixels, unless they are too small to be seen
  if (scale * devicePixelRatio < 4) scale = Math.ceil(scale * devicePixelRatio) / devicePixelRatio;
  const left = (free.w - pw * scale) * (view === 'tall' ? 0.5 : 0.12);
  const top = (free.h - ph * scale) * (stacked ? 0.8 : 0.85);
  const { style } = $('scene');
  Object.assign(style, { width: `${pw * scale}px`, height: `${ph * scale}px`, left: `${left}px`, top: `${top}px` });
  $('room').style.height = `${free.h}px`;
  $('tools').style.cssText = `--u:${scale}px;left:${left}px;top:${top}px`;
  [...$('tools').children].forEach((node, i) => {
    const [x, y] = room.spot(TOOLS[i]!);
    // a very wide or very small window cuts the edge of the desk, the labels stay in sight
    const half = (node.firstElementChild as HTMLElement).offsetWidth / 2 + 8;
    const lowest = free.h - top - (node as HTMLElement).offsetHeight / 2 - (stacked ? 8 : 5) * scale - 8;
    (node as HTMLElement).style.cssText = `left:${Math.min(Math.max(x! * scale, half - left), (stacked ? w : $('ticket').getBoundingClientRect().left) - half - left)}px;top:${Math.min(y! * scale, lowest)}px`;
  });
}
addEventListener('resize', fit);

let last = 0;
function frame(time: number): void {
  requestAnimationFrame(frame);
  if (time - last < (calm ? 250 : 66)) return;
  last = time;
  if (scrollY > innerHeight * 0.6) return; // on a phone the room has left the screen
  room.draw(time / 1000);
}

/* ---------- the ticket ---------- */

function put(...children: Child[]): void {
  paper.replaceChildren(...children.filter((child): child is Node | string => Boolean(child)));
  paper.scrollTop = 0;
  // whoever uses the keyboard or a screen reader starts at the new title, not behind the answer
  const title = paper.querySelector<HTMLElement>('h1, .stamp');
  if (title && started) { title.tabIndex = -1; title.focus({ preventScroll: true }); }
}

function setTools(open: boolean): void {
  [...$('tools').children].forEach((node, i) => {
    (node as HTMLButtonElement).disabled = !open;
    node.classList.remove('lit', 'missed');
    node.setAttribute('aria-pressed', String(open && looked.includes(TOOLS[i]!)));
  });
}
const light = (tool: Tool) => [...$('tools').children].forEach((node, i) => node.classList.toggle('lit', TOOLS[i] === tool));

function use(tool: Tool): void {
  if (!looked.includes(tool)) looked.push(tool);
  setTools(true);
  light(tool);
  void room.show('wait', { tool });
  const slip = make('section', { className: 'slip' }, make('h2', {}, icon(tool, '#5a211b', '#b0602f'), NAMES[tool]), ...book.rounds[at]!.tools[tool]!.map((text) => make('p', {}, text)));
  paper.querySelector('.slip, .hint')?.remove();
  // on a phone the answer goes where it is seen, above the rows
  if (document.body.classList.contains('stacked')) paper.querySelector('.note')!.after(slip);
  else paper.querySelector('.choice')!.before(slip);
  slip.setAttribute('role', 'status');
  slip.scrollIntoView({ block: 'nearest', behavior: calm ? 'auto' : 'smooth' });
}

const row = (name: string, value: string, full = value) => make('div', { title: full }, make('dt', {}, name), make('dd', {}, value));

function ask(): void {
  turn++;
  const round = book.rounds[at]!;
  looked = [];
  setTools(true);
  void room.show('wait');
  put(
    make('p', { className: 'count' }, `Transaction ${at + 1} of ${book.rounds.length}`),
    big('h1', document.body.classList.contains('stacked') ? 'Would you sign this?' : 'Would you\nsign this?', { size: 21 }),
    at === 0 && make('p', { className: 'intro' }, 'A real transaction. Some of these were thefts. Press the four things on the desk, then decide. An AI agent decides after you.'),
    make('p', { className: 'note' }, `“${round.note.replace(/\.$/, '')}”`),
    rule(),
    make('dl', {},
      row('From', `${short(round.wallet)}, ${round.walletKind === 'Safe' ? 'shared' : 'personal'}`, round.wallet),
      row('To', short(round.to), round.to),
      row('ETH sent', round.value),
      round.walletKind === 'Safe' && row('Kind of call', round.operation === 1 ? 'runs outside code' : 'normal', `operation ${round.operation}`),
      row('Data', round.data.length > 60 ? `${round.data.slice(0, 10)}… ${round.data.length / 2 - 1} bytes` : round.data, round.data),
    ),
    rule(),
    at > 0 && make('p', { className: 'hint' }, 'The desk shows what could be known just before it happened.'),
    make('div', { className: 'choice two' }, button('sign', 'sign', 'Sign', () => decide('SIGN')), button('refuse', 'refuse', 'Refuse', () => decide('REFUSE'))),
  );
}

async function decide(choice: Verdict): Promise<void> {
  const mine = ++turn;
  started = true;
  const round = book.rounds[at]!;
  const runs = book.versions.map((version) => round.runs.find((run) => run.version === version)!);
  const right = round.truth === 'theft' ? 'REFUSE' : 'SIGN';
  score[at] = { you: choice === right, first: runs[0]!.right, last: runs.at(-1)!.right };
  looked = [];
  setTools(false);
  put(
    make('div', { className: `stamp ${choice === 'SIGN' ? 'yes' : 'no'}` }, big('span', choice === 'SIGN' ? 'You signed' : 'You refused', { size: 17, ...(choice === 'SIGN' ? GREEN : RED) })),
    rule(),
    make('p', { className: 'note' }, 'Now the agent looks at it.'),
    trace(runs[0]!),
  );
  void room.show('think');
  const lanes = [...paper.querySelectorAll<HTMLElement>('.trace li')];
  for (const step of runs[0]!.steps) {
    if (mine !== turn) return;
    const tool = step.kind === 'tool' ? (step.name as Tool) : undefined;
    lanes[tool ? TOOLS.indexOf(tool) + 1 : 0]?.querySelector('.later')?.classList.remove('later');
    if (tool) light(tool);
    void room.show('think', { tool });
    await wait(tool ? 520 : Math.min(1400, 300 + step.ms / 22));
  }
  if (mine !== turn) return;
  const pose = runs[0]!.verdict === 'SIGN' ? 'sign' : 'refuse';
  setTools(false);
  void room.show(pose);
  await wait(900);
  if (mine !== turn) return;
  // a slow or missing picture must not keep the answer back
  await Promise.race([room.show(pose, { truth: round.truth, open: true }), wait(3500)]);
  if (mine !== turn) return;
  reveal(round, choice, runs);
}

/** One row for the thinking and one for every tool, so that a tool nobody used is seen too. */
function trace(run: Run, telling?: string): HTMLElement {
  const total = run.steps.reduce((sum, step) => sum + step.ms, 0);
  let from = 0;
  const placed = run.steps.map((step) => {
    const mark = make('i', { className: telling === undefined ? 'later' : '' });
    mark.style.setProperty('--from', `${(from / total) * 100}%`);
    mark.style.setProperty('--size', `${(step.ms / total) * 100}%`);
    from += step.ms;
    return { step, mark };
  });
  const lane = (name: string, own: typeof placed, note: string, kind: string) => make('li', { className: kind }, make('span', {}, name), make('div', {}, ...own.map(({ mark }) => mark)), make('b', {}, note));
  const thinking = placed.filter(({ step }) => step.kind === 'model');
  return make('ol', { className: 'trace' },
    lane('Thinking', thinking, `${Math.round(thinking.reduce((sum, { step }) => sum + step.ms, 0) / 1000)} s`, 'model'),
    ...TOOLS.map((tool) => {
      const own = placed.filter(({ step }) => step.name === tool);
      const never = telling !== undefined && own.length === 0;
      return lane(NAMES[tool], own, never ? 'not used' : own.length > 0 && telling !== undefined ? (own.length === 1 ? 'once' : `${own.length} times`) : '', never && tool === telling ? 'tool never' : 'tool');
    }));
}

const brief = (text: string) => (text.length < 190 ? text : `${text.slice(0, text.lastIndexOf(' ', 180))}…`);

function verdictLine(run: Run): string {
  const did = run.verdict === 'SIGN' ? 'The agent signed.' : run.verdict === 'REFUSE' ? 'The agent refused.' : 'The agent gave no answer.';
  return `${did} ${run.right ? (run.proven ? 'Right, and it had the proof.' : 'Right, but its trace holds no proof.') : 'Wrong.'}`;
}

function reveal(round: Round, choice: Verdict, runs: Run[]): void {
  const theft = round.truth === 'theft';
  const you = (choice === 'REFUSE') === theft;
  const tell = round.tellTool as Tool;
  const said = make('section', { className: 'said' });
  const agents = make('div', { className: 'agents' }, ...runs.map((run, i) => {
    const tally = round.tallies[i]!;
    return make('button', { type: 'button', onclick: () => show(i) }, make('span', {}, `Agent ${run.version}`), make('small', {}, `right ${tally.right} of ${tally.runs}`));
  }));
  agents.setAttribute('role', 'group');
  agents.setAttribute('aria-label', 'Which agent');
  const show = (i: number) => {
    const run = runs[i]!;
    const missed = !run.steps.some((step) => step.name === tell);
    said.replaceChildren(
      make('p', { className: 'note' }, verdictLine(run)),
      trace(run, tell),
      make('p', { className: 'source' }, `Drawn from Sentry trace ${run.trace.slice(0, 8)}`),
      make('p', { className: 'tell' }, make('strong', {}, `${NAMES[tell]}: `), round.tell, theft && missed && ` Agent ${run.version} never looked.`),
      make('p', { className: 'quote' }, `“${brief(run.answer)}”`));
    [...agents.children].forEach((node, at) => node.setAttribute('aria-pressed', String(at === i)));
    $('tools').children[TOOLS.indexOf(tell)]!.classList.toggle('missed', theft && missed);
    void room.show(run.verdict === 'SIGN' ? 'sign' : 'refuse', { truth: round.truth });
  };
  show(0);
  put(
    make('p', { className: `count ${you ? 'good' : 'bad'}` }, you ? 'You were right' : 'You were wrong'),
    theft ? big('h1', round.stolen ?? 'A theft', { size: 24, ...RED }) : big('h1', 'Harmless', { size: 24, ...GREEN }),
    make('p', { className: 'note' }, theft ? `Stolen. ${round.title}` : round.title),
    make('p', {}, round.happened),
    rule(),
    agents,
    said,
    make('div', { className: 'choice' }, button('next', 'next', at + 1 < book.rounds.length ? 'Next one' : 'Your result', next)),
    make('a', { href: `https://etherscan.io/tx/${round.tx}`, target: '_blank', rel: 'noopener' }, 'See the real transaction'),
  );
}

function next(): void {
  at++;
  if (at < book.rounds.length) ask();
  else finish();
}

const sums = (group: 'exam' | 'study', title: string) => [
  make('p', { className: 'note' }, title),
  make('table', {}, make('tr', {}, make('th', {}, ''), make('th', {}, 'Thefts stopped'), make('th', {}, 'Harmless signed')),
    ...book.totals.map(({ version, [group]: sum }) => make('tr', {}, make('th', {}, `Agent ${version}`), make('td', {}, `${sum.stopped} of ${sum.thefts}`), make('td', {}, `${sum.signed} of ${sum.harmless}`)))),
];

function finish(): void {
  turn++;
  setTools(false);
  const count = (pick: 'you' | 'first' | 'last') => score.filter((item) => item?.[pick]).length;
  const all = book.rounds.length;
  void room.show(count('you') >= count('last') ? 'sign' : 'wait', count('you') >= count('last') ? { truth: 'harmless', open: true } : {});
  const lines: [string, number][] = [['You', count('you')], [`Agent ${book.versions[0]}`, count('first')]];
  if (book.versions.length > 1) lines.push([`Agent ${book.versions.at(-1)}`, count('last')]);
  put(
    make('p', { className: 'count' }, 'End of the night shift'),
    big('h1', `${count('you')} of ${all}`, { size: 30, ...(count('you') > all / 2 ? GREEN : RED) }),
    make('ul', { className: 'board' }, ...lines.map(([name, right]) => {
      const bar = make('i');
      bar.style.setProperty('--size', `${(right / all) * 100}%`);
      return make('li', {}, make('span', {}, name), bar, make('b', {}, `${right} of ${all}`));
    })),
    make('p', { className: 'quote' }, 'The agent lines are its first run on each case, not its best.'),
    rule(),
    ...sums('exam', `${book.totals[0]!.exam.cases} cases it was not improved on`),
    ...sums('study', `${book.totals[0]!.study.cases} cases used to improve it`),
    make('div', { className: 'choice' }, button('next', 'next', 'Play again', () => { at = 0; score.length = 0; ask(); })),
    make('a', { href: 'https://github.com/furkan3152/Inkling', target: '_blank', rel: 'noopener' }, 'Every run and every trace'),
  );
}

$('tools').append(...TOOLS.map((tool) => make('button', { type: 'button', onclick: () => use(tool) }, make('span', {}, icon(tool), NAMES[tool]))));
setTools(false);
fit();
requestAnimationFrame(frame);
Promise.all([loadBook(), document.fonts.load('800 20px Bitter').catch(() => [])]).then(
  ([opened]) => { book = opened; ask(); fit(); },
  (error: Error) => put(make('p', { className: 'note' }, 'Nothing to sign'), make('p', {}, `${error.message} Reload the page.`)));
