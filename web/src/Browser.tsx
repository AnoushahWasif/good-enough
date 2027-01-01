import { useState } from 'react';
import { isRight, label, nameOf, percent, results, type Question } from './scores';

const MODELS = Object.keys(results.models);
const PAGE = 10;
const OUTCOMES = { wrong: 'Wrong', right: 'Right', any: 'Right or wrong' };
type Outcome = keyof typeof OUTCOMES;

function Card({ question }: { question: Question }) {
  return (
    <li className="card question">
      <h3>
        <a href={`https://nvd.nist.gov/vuln/detail/${question.id}`} rel="noreferrer">
          {question.id}
        </a>
      </h3>
      <p className="description">{question.text}</p>
      <p>
        Official answer: <strong>{nameOf(question.answer)}</strong>
      </p>
      <ul className="answers">
        {MODELS.map((model) => {
          const given = question.answers[model];
          if (!given) return null;
          const right = isRight(question, model);
          return (
            <li key={model}>
              <span className={right ? 'mark right' : 'mark wrong'} aria-hidden="true">
                {right ? '✓' : '✗'}
              </span>
              <span>
                <span className="hidden">{right ? 'Right: ' : 'Wrong: '}</span>
                {label(model)}: {given.said ? nameOf(given.said) : `“${given.text ?? ''}”`}
                {given.sure !== undefined && (
                  <span className="quiet"> ({percent(given.sure)} sure)</span>
                )}
              </span>
            </li>
          );
        })}
      </ul>
    </li>
  );
}

export function Browser() {
  const [model, setModel] = useState('classifier');
  const [outcome, setOutcome] = useState<Outcome>('wrong');
  const [search, setSearch] = useState('');
  const [limit, setLimit] = useState(PAGE);

  const wanted = search.trim().toLowerCase();
  const found = results.sets.test.filter(
    (q) =>
      (outcome === 'any' || isRight(q, model) === (outcome === 'right')) &&
      `${q.id} ${q.text ?? ''} ${nameOf(q.answer)}`.toLowerCase().includes(wanted),
  );
  const again = <T,>(set: (value: T) => void) => (value: T) => {
    set(value);
    setLimit(PAGE);
  };

  return (
    <section aria-labelledby="questions">
      <h2 id="questions">Look at the questions</h2>
      <div className="controls">
        <label>
          <span>Model</span>
          <select
            value={model}
            onChange={(event) => {
              again(setModel)(event.target.value);
            }}
          >
            {MODELS.map((name) => (
              <option key={name} value={name}>
                {label(name)}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span>Its answer was</span>
          <select
            value={outcome}
            onChange={(event) => {
              again(setOutcome)(event.target.value as Outcome);
            }}
          >
            {Object.entries(OUTCOMES).map(([key, name]) => (
              <option key={key} value={key}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span>Contains</span>
          <input
            type="search"
            value={search}
            placeholder="WordPress, SQL injection, …"
            onChange={(event) => {
              again(setSearch)(event.target.value);
            }}
          />
        </label>
      </div>
      <p role="status">
        {found.length === 0
          ? 'No question fits. Try another word.'
          : `${found.length} of ${results.sets.test.length} questions`}
      </p>
      <ul className="questions">
        {found.slice(0, limit).map((question) => (
          <Card key={question.id} question={question} />
        ))}
      </ul>
      {found.length > limit && (
        <button
          type="button"
          onClick={() => {
            setLimit(limit + PAGE);
          }}
        >
          Show {Math.min(PAGE, found.length - limit)} more
        </button>
      )}
    </section>
  );
}
