import file from './results.json';

export interface Given {
  /** The type the answer means, or null when it couldn't be read. */
  said: string | null;
  /** How likely the model found its own answer. The lookup doesn't say. */
  sure?: number;
  text?: string;
}

export interface Question {
  id: string;
  answer: string;
  named: boolean;
  text?: string;
  answers: Record<string, Given>;
}

export interface Pair {
  first: string;
  second: string;
  cutoff: number;
}

interface Results {
  names: Record<string, string>;
  routes: Pair[];
  models: Record<string, { seconds: number; machine: string }>;
  sets: { tune: Question[]; test: Question[] };
}

export const results: Results = file;
export const OTHER = 'other';

export const LABELS: Record<string, string> = {
  classifier: 'Simple classifier',
  lookup: 'Name lookup',
  'qwen2.5-coder-3b': 'qwen 3B',
  'qwen2.5-coder-7b': 'qwen 7B',
};

export const label = (model: string) => LABELS[model] ?? model;
export const nameOf = (type: string) => results.names[type] ?? type;

export const isRight = (question: Question, model: string) =>
  question.answers[model]?.said === question.answer;

export const isUnsure = (question: Question, model: string, cutoff: number) =>
  (question.answers[model]?.sure ?? 0) < cutoff;

export const countRight = (questions: Question[], model: string) =>
  questions.filter((q) => isRight(q, model)).length;

/** The first model keeps what it's sure of, the second one answers the rest. */
export function route(questions: Question[], pair: Pair, cutoff = pair.cutoff) {
  const passed = questions.filter((q) => isUnsure(q, pair.first, cutoff));
  const right = questions.filter((q) =>
    isRight(q, isUnsure(q, pair.first, cutoff) ? pair.second : pair.first),
  );
  return { passed: passed.length, right: right.length };
}

/** More or fewer right answers per 100 questions than the first model alone. */
export function gain(questions: Question[], pair: Pair, cutoff: number) {
  const difference = route(questions, pair, cutoff).right - countRight(questions, pair.first);
  return (100 * difference) / questions.length;
}

/** The 95% Wilson range of a share, the same one the README uses. */
export function range(right: number, of: number): [number, number] {
  const z = 1.959964;
  const share = right / of;
  const middle = share + (z * z) / (2 * of);
  const spread = z * Math.sqrt((share * (1 - share)) / of + (z * z) / (4 * of * of));
  const size = 1 + (z * z) / of;
  return [Math.max(0, (middle - spread) / size), Math.min(1, (middle + spread) / size)];
}

// Python rounds 37.25 to 37.2. Rounding it up here would contradict the README.
const PERCENT = new Intl.NumberFormat('en', {
  style: 'percent',
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
  roundingMode: 'halfEven',
});
export const percent = (share: number) => PERCENT.format(share);
export const signed = (n: number) => `${n > 0 ? '+' : n < 0 ? '−' : ''}${Math.abs(n).toFixed(1)}`;
