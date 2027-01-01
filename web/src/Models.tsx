import { useState } from 'react';
import { countRight, label, OTHER, percent, range, results, route, type Question } from './scores';

const SHOWN = {
  all: { name: 'All questions', keep: () => true },
  listed: { name: 'The 20 listed types', keep: (q: Question) => q.answer !== OTHER },
  other: { name: 'Only “other”', keep: (q: Question) => q.answer === OTHER },
};
type Shown = keyof typeof SHOWN;

export function Models() {
  const [shown, setShown] = useState<Shown>('all');
  const questions = results.sets.test.filter(SHOWN[shown].keep);
  const rows = [
    ...Object.keys(results.models).map((model) => ({
      name: label(model),
      right: countRight(questions, model),
    })),
    ...results.routes.map((pair) => ({
      name: `${label(pair.first)}, unsure ones to ${label(pair.second)}`,
      right: route(questions, pair).right,
    })),
    { name: 'Always “other”', right: questions.filter((q) => q.answer === OTHER).length },
  ].sort((a, b) => b.right - a.right);

  return (
    <section aria-labelledby="models">
      <h2 id="models">Who gets it right</h2>
      <fieldset className="choices">
        <legend>Count</legend>
        {(Object.keys(SHOWN) as Shown[]).map((key) => (
          <label key={key}>
            <input
              type="radio"
              name="shown"
              checked={shown === key}
              onChange={() => {
                setShown(key);
              }}
            />
            <span>{SHOWN[key].name}</span>
          </label>
        ))}
      </fieldset>
      <div className="card">
        <table className="bars">
          <caption>
            Right answers out of {questions.length} test questions. The thin line is the range the
            true score is likely in.
          </caption>
          <thead>
            <tr>
              <th scope="col">Model</th>
              <th scope="col" className="plot">
                <span className="hidden">Chart</span>
              </th>
              <th scope="col">Right</th>
              <th scope="col">Likely range</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(({ name, right }) => {
              const [low, high] = range(right, questions.length);
              return (
                <tr key={name}>
                  <th scope="row">{name}</th>
                  <td className="plot" aria-hidden="true">
                    <div className="track">
                      <div className="bar" style={{ width: percent(right / questions.length) }} />
                      <div
                        className="whisker"
                        style={{ left: percent(low), width: percent(high - low) }}
                      />
                    </div>
                  </td>
                  <td className="value">{percent(right / questions.length)}</td>
                  <td className="range">
                    {percent(low)} to {percent(high)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p>
        The AI models lose on “other”: they rarely say that nothing on the list fits. On the listed
        types, qwen 7B does as well as the classifier. It isn’t an even contest, because the
        classifier learned from 9,404 labelled examples and the AI models saw none.
      </p>
    </section>
  );
}
