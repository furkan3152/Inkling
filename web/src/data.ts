export type Verdict = 'SIGN' | 'REFUSE' | 'NONE';
export interface Step { kind: 'model' | 'tool'; name: string; ms: number; tokens?: number }
export interface Run { version: string; verdict: Verdict; right: boolean; proven: boolean; answer: string; steps: Step[]; tokens: number; trace: string }
export interface Tally { version: string; runs: number; right: number; proven: number }
export interface Round {
  id: string; title: string; truth: 'theft' | 'harmless'; note: string; date: string;
  wallet: string; walletKind: string; to: string; value: string; operation: number; data: string;
  happened: string; tell: string; tellTool: string; stolen?: string | null; tx: string;
  tools: Record<string, string[]>;
  runs: Run[]; tallies: Tally[];
}
interface Sum { cases: number; thefts: number; stopped: number; harmless: number; signed: number }
export interface Total { version: string; exam: Sum; study: Sum }
export interface Book { model: string; versions: string[]; rounds: Round[]; totals: Total[] }

export const loadBook = async (): Promise<Book> => {
  const answer = await fetch(`${import.meta.env.BASE_URL}book.json`);
  if (!answer.ok) throw new Error('The case book did not open.');
  return answer.json();
};
