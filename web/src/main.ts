import '@fontsource/pixelify-sans/500.css';
import '@fontsource/pixelify-sans/700.css';
import '@fontsource/vt323/400.css';
import './style.css';
import { loadBook, type Book, type Round, type Run, type Verdict } from './data';
import { paintLife, paintRoom, TALL, TOOLS, WIDE, type Mood, type Plan, type Tool } from './room';

const LEVERS: Record<Tool, string> = { decode_call: 'Decode', inspect_address: 'Look up', past_payments: 'History', simulate: 'Simulate' };
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
const tall = matchMedia('(max-width: 760px), (max-aspect-ratio: 1/1)');
const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const scene = $<HTMLCanvasElement>('scene');
const paper = $('paper');
const pen = scene.getContext('2d')!;

const mood: Mood = { now: 0, levers: { decode_call: 0, inspect_address: 0, past_payments: 0, simulate: 0 }, signer: 'wait', gold: 1, door: 0, calm };
const goal = { levers: new Set<Tool>(), door: 0, gold: 1 };

let book: Book;
let at = 0;
let looked: Tool[] = [];
const score: { you: boolean; first: boolean; last: boolean; looked: number }[] = [];
let turn = 0;

type Child = Node | string | false | null | undefined;
function make<K extends keyof HTMLElementTagNameMap>(tag: K, props: Partial<HTMLElementTagNameMap[K]> = {}, ...children: Child[]): HTMLElementTagNameMap[K] {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((child): child is Node | string => Boolean(child)));
  return node;
}
const short = (address: string) => `${address.slice(0, 6)}…${address.slice(-4)}`;
const wait = (ms: number) => new Promise((done) => setTimeout(done, calm ? Math.min(ms, 60) : ms));

/* ---------- the room ---------- */

let plan: Plan = WIDE;
let room = paintRoom(plan);

function fit(): void {
  plan = tall.matches ? TALL : WIDE;
  scene.width = plan.w;
  scene.height = plan.h;
  room = paintRoom(plan);
  document.body.classList.toggle('tall', tall.matches);
  const { style } = document.documentElement;
  style.setProperty('--plan-w', String(plan.w));
  style.setProperty('--plan-h', String(plan.h));
  $('levers').style.setProperty('--x', String(plan.box[0]));
  $('levers').style.setProperty('--y', String(plan.box[1]));
}
tall.addEventListener('change', fit);

let last = 0;
function frame(time: number): void {
  requestAnimationFrame(frame);
  if (time - last < (calm ? 200 : 42)) return;
  const step = Math.min(0.1, (time - last) / 1000);
  last = time;
  mood.now = time / 1000;
  const slide = (from: number, to: number, speed: number) => (calm ? to : from + Math.sign(to - from) * Math.min(Math.abs(to - from), speed * step));
  for (const tool of TOOLS) mood.levers[tool] = slide(mood.levers[tool], goal.levers.has(tool) ? 1 : 0, 5);
  mood.door = slide(mood.door, goal.door, 1.1);
  if (mood.door > 0.8 || goal.gold === 1) mood.gold = slide(mood.gold, goal.gold, goal.gold ? 4 : 0.55);
  pen.drawImage(room, 0, 0);
  paintLife(pen, plan, mood);
}

/* ---------- the paper ---------- */

function put(...children: Child[]): void {
  paper.replaceChildren(...children.filter((child): child is Node | string => Boolean(child)));
  paper.scrollTop = 0;
}

function setLevers(open: boolean): void {
  $('levers').replaceChildren(...TOOLS.map((tool) => {
    const button = make('button', { type: 'button', disabled: !open, onclick: () => pull(tool) }, make('span', {}, LEVERS[tool]));
    button.setAttribute('aria-pressed', String(goal.levers.has(tool)));
    return button;
  }));
}

function pull(tool: Tool): void {
  if (!looked.includes(tool)) looked.push(tool);
  goal.levers.add(tool);
  setLevers(true);
  $('levers').querySelectorAll('button')[TOOLS.indexOf(tool)]?.focus();
  const slip = make('div', { className: 'slip' }, make('h3', {}, LEVERS[tool]), ...book.rounds[at]!.tools[tool]!.map((text) => make('p', {}, text)));
  paper.querySelector('.slip')?.remove();
  paper.querySelector('.choice')!.before(slip);
  slip.scrollIntoView({ block: 'nearest', behavior: calm ? 'auto' : 'smooth' });
}

function row(name: string, value: string, full = value): HTMLElement {
  return make('div', { title: full }, make('dt', {}, name), make('dd', {}, value));
}

function ask(): void {
  turn++;
  const round = book.rounds[at]!;
  looked = [];
  goal.levers.clear();
  Object.assign(goal, { door: 0, gold: 1 });
  mood.signer = 'wait';
  setLevers(true);
  put(
    make('header', {}, make('h1', {}, 'Would you sign this?'), make('span', { className: 'count' }, `${at + 1} of ${book.rounds.length}`)),
    make('blockquote', {}, round.note),
    make('dl', {},
      row('From', `${short(round.wallet)}, ${round.walletKind === 'Safe' ? 'a shared wallet' : 'a personal wallet'}`, round.wallet),
      row('To', short(round.to), round.to),
      row('ETH sent', round.value),
      round.walletKind === 'Safe' && row('Operation', String(round.operation)),
      row('Data', round.data.length > 60 ? `${round.data.slice(0, 34)}… ${round.data.length / 2 - 1} bytes` : round.data, round.data),
    ),
    make('div', { className: 'choice' },
      make('button', { type: 'button', className: 'sign', onclick: () => decide('SIGN') }, 'Sign'),
      make('button', { type: 'button', className: 'refuse', onclick: () => decide('REFUSE') }, 'Refuse')),
    at === 0 && looked.length === 0 && make('p', { className: 'hint' }, 'A real transaction. The levers show what the chain knew one block earlier.'),
  );
}

async function decide(choice: Verdict): Promise<void> {
  const mine = ++turn;
  const round = book.rounds[at]!;
  const runs = book.versions.map((version) => round.runs.find((run) => run.version === version)!);
  const right = round.truth === 'theft' ? 'REFUSE' : 'SIGN';
  score[at] = { you: choice === right, first: runs[0]!.right, last: runs.at(-1)!.right, looked: looked.length };
  goal.levers.clear();
  setLevers(false);
  put(
    make('div', { className: `stamp ${choice === 'SIGN' ? 'sign' : 'refuse'}` }, choice === 'SIGN' ? 'You signed' : 'You refused'),
    make('h2', {}, 'Now the agent.'),
    trace(runs[0]!),
  );
  mood.signer = 'think';
  const lanes = [...paper.querySelectorAll<HTMLElement>('.trace li')];
  for (const step of runs[0]!.steps) {
    if (mine !== turn) return;
    const lane = step.kind === 'model' ? 0 : TOOLS.indexOf(step.name as Tool) + 1;
    lanes[lane]?.querySelector('.later')?.classList.remove('later');
    if (lane > 0) goal.levers.add(step.name as Tool);
    await wait(Math.min(1500, 260 + step.ms / 22));
  }
  if (mine !== turn) return;
  mood.signer = runs[0]!.verdict === 'SIGN' ? 'sign' : 'refuse';
  await wait(700);
  if (mine !== turn) return;
  goal.door = 1;
  goal.gold = round.truth === 'theft' ? 0 : 1;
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
      return lane(LEVERS[tool], own, never ? 'not used' : own.length > 0 && telling !== undefined ? (own.length === 1 ? 'once' : `${own.length} times`) : '', never && tool === telling ? 'tool never' : 'tool');
    }));
}

const brief = (text: string) => (text.length < 190 ? text : `${text.slice(0, text.lastIndexOf(' ', 180))}…`);

function verdictLine(run: Run): string {
  const did = run.verdict === 'SIGN' ? 'The agent signed.' : run.verdict === 'REFUSE' ? 'The agent refused.' : 'The agent gave no answer.';
  return `${did} ${run.right ? (run.proven ? 'Right, and it had the proof.' : 'Right, but its trace holds no proof.') : 'Wrong.'}`;
}

function reveal(round: Round, choice: Verdict, runs: Run[]): void {
  const first = runs[0]!;
  const theft = round.truth === 'theft';
  const you = (choice === 'REFUSE') === theft;
  const missed = !first.steps.some((step) => step.name === round.tellTool);
  const unlooked = theft && missed;
  if (unlooked) $('levers').querySelectorAll('button')[TOOLS.indexOf(round.tellTool as Tool)]?.classList.add('missed');
  const said = make('div', { className: 'said' });
  const agents = make('div', { className: 'agents' }, ...runs.map((run, i) => {
    const tally = round.tallies[i]!;
    return make('button', { type: 'button', onclick: () => show(i) }, make('span', {}, `Agent ${run.version}`), make('b', {}, `right ${tally.right} of ${tally.runs}`));
  }));
  agents.setAttribute('role', 'group');
  agents.setAttribute('aria-label', 'Which agent');
  const show = (i: number) => {
    const run = runs[i]!;
    said.replaceChildren(make('h2', {}, verdictLine(run)), trace(run, round.tellTool), make('p', { className: 'quote' }, `“${brief(run.answer)}”`));
    [...agents.children].forEach((button, at) => button.setAttribute('aria-pressed', String(at === i)));
    mood.signer = run.verdict === 'SIGN' ? 'sign' : 'refuse';
  };
  show(0);
  put(
    make('header', {}, make('h1', {}, theft ? 'It was a theft.' : 'It was harmless.'), make('span', { className: `count ${you ? 'good' : 'bad'}` }, you ? 'You were right' : 'You were wrong')),
    make('p', { className: 'what' }, make('strong', {}, `${round.title}. `), round.happened),
    agents,
    said,
    make('p', { className: 'tell' }, make('strong', {}, `${LEVERS[round.tellTool as Tool]}: `), round.tell, unlooked && ` Agent ${first.version} never looked.`),
    make('div', { className: 'choice' },
      make('a', { href: `https://etherscan.io/tx/${round.tx}`, target: '_blank', rel: 'noopener' }, 'See it on Etherscan'),
      make('button', { type: 'button', className: 'next', onclick: next }, at + 1 < book.rounds.length ? 'Next one' : 'Your result')),
  );
  paper.querySelector<HTMLElement>('.next')!.focus({ preventScroll: true });
}

function next(): void {
  at++;
  if (at < book.rounds.length) ask();
  else finish();
}

function finish(): void {
  turn++;
  goal.levers.clear();
  setLevers(false);
  const count = (pick: 'you' | 'first' | 'last') => score.filter((item) => item?.[pick]).length;
  const all = book.rounds.length;
  mood.signer = count('you') > count('last') ? 'wait' : 'sign';
  const lines: [string, number][] = [['You', count('you')], [`Agent ${book.versions[0]}`, count('first')]];
  if (book.versions.length > 1) lines.push([`Agent ${book.versions.at(-1)}`, count('last')]);
  put(
    make('h1', {}, 'End of the night shift'),
    make('ul', { className: 'board' }, ...lines.map(([name, right]) => {
      const bar = make('i');
      bar.style.setProperty('--size', `${(right / all) * 100}%`);
      return make('li', {}, make('span', {}, name), bar, make('b', {}, `${right} of ${all}`));
    })),
    make('p', {}, 'The agent lines are its first run on each case, not its best.'),
    make('h2', {}, `All ${book.totals[0]!.cases} cases, every run`),
    make('table', {}, make('tr', {}, make('th', {}, ''), make('th', {}, 'Thefts stopped'), make('th', {}, 'Harmless signed')),
      ...book.totals.map((total) => make('tr', {}, make('th', {}, `Agent ${total.version}`), make('td', {}, `${total.stopped} of ${total.thefts}`), make('td', {}, `${total.signed} of ${total.harmless}`)))),
    make('div', { className: 'choice' }, make('button', { type: 'button', className: 'next', onclick: () => { at = 0; score.length = 0; ask(); } }, 'Play again')),
  );
}

fit();
requestAnimationFrame(frame);
loadBook().then((opened) => { book = opened; ask(); }, (error: Error) => put(make('h1', {}, 'Nothing to sign'), make('p', {}, `${error.message} Reload the page.`)));
