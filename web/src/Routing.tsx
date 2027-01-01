import { useState, type PointerEvent } from 'react';
import { countRight, gain, label, results, route, signed, type Pair } from './scores';
import { useWidth } from './useWidth';

const STEPS = Array.from({ length: 21 }, (_, n) => n / 20);
const HEIGHT = 280;
const EDGE = { top: 16, right: 16, bottom: 44, left: 44 };
const SETS = [
  { key: 'tune', name: 'Practice questions', count: results.sets.tune.length },
  { key: 'test', name: 'Test questions', count: results.sets.test.length },
] as const;

const whole = (share: number) => `${Math.round(100 * share)}%`;

function Chart({ pair, cutoff }: { pair: Pair; cutoff: number }) {
  const [box, width] = useWidth(640);
  const [pointed, setPointed] = useState<number | null>(null);
  const lines = SETS.map((s) => ({
    ...s,
    gains: STEPS.map((step) => gain(results.sets[s.key], pair, step)),
  }));
  const all = lines.flatMap((line) => line.gains);
  const step = Math.max(...all) - Math.min(...all) > 15 ? 5 : 2;
  const top = Math.ceil(Math.max(...all, 1) / step) * step;
  const bottom = Math.floor(Math.min(...all, -1) / step) * step;
  const ticks = Array.from({ length: (top - bottom) / step + 1 }, (_, n) => bottom + n * step);

  const plotWidth = width - EDGE.left - EDGE.right;
  const x = (share: number) => EDGE.left + share * plotWidth;
  const y = (value: number) =>
    EDGE.top + ((top - value) / (top - bottom)) * (HEIGHT - EDGE.top - EDGE.bottom);

  const point = (event: PointerEvent<SVGSVGElement>) => {
    const share = (event.clientX - event.currentTarget.getBoundingClientRect().left - EDGE.left) /
      plotWidth;
    setPointed(Math.min(20, Math.max(0, Math.round(share * 20))));
  };
  const at = pointed ?? Math.round(cutoff * 20);
  const share = STEPS[at] ?? 0;

  return (
    <div className="chart" ref={box}>
      <ul className="legend">
        {lines.map((line) => (
          <li key={line.key}>
            <span className={`key ${line.key}`} aria-hidden="true" />
            {line.name}
          </li>
        ))}
      </ul>
      <svg
        width={width}
        height={HEIGHT}
        role="img"
        aria-label="Right answers gained or lost per 100 questions at each cut-off. The numbers are in the table below."
        onPointerMove={point}
        onPointerDown={point}
        onPointerLeave={() => {
          setPointed(null);
        }}
      >
        {ticks.map((tick) => (
          <g key={tick}>
            <line className="grid" x1={EDGE.left} x2={width - EDGE.right} y1={y(tick)} y2={y(tick)} />
            <text className="tick" x={EDGE.left - 8} y={y(tick) + 4} textAnchor="end">
              {tick > 0 ? `+${tick}` : tick < 0 ? `−${-tick}` : 0}
            </text>
          </g>
        ))}
        <line className="zero" x1={EDGE.left} x2={width - EDGE.right} y1={y(0)} y2={y(0)} />
        {[0, 0.25, 0.5, 0.75, 1].map((tick) => (
          <text key={tick} className="tick" x={x(tick)} y={HEIGHT - 24} textAnchor="middle">
            {whole(tick)}
          </text>
        ))}
        <text className="tick" x={x(0.5)} y={HEIGHT - 6} textAnchor="middle">
          Passed on when less sure than
        </text>
        <line className="cross" x1={x(share)} x2={x(share)} y1={EDGE.top} y2={HEIGHT - EDGE.bottom} />
        {lines.map((line) => (
          <g key={line.key} className={line.key}>
            <polyline
              points={line.gains.map((g, n) => `${x(STEPS[n] ?? 0)},${y(g)}`).join(' ')}
            />
            <circle cx={x(share)} cy={y(line.gains[at] ?? 0)} r="5" />
          </g>
        ))}
      </svg>
      {pointed !== null && (
        <div
          className="tip"
          style={share > 0.5 ? { right: width - x(share) + 12 } : { left: x(share) + 12 }}
        >
          <div>Less than {whole(share)} sure</div>
          {lines.map((line) => (
            <div key={line.key}>
              <span className={`key ${line.key}`} /> <strong>{signed(line.gains[at] ?? 0)}</strong>{' '}
              {line.name.toLowerCase()}
            </div>
          ))}
        </div>
      )}
      <details>
        <summary>The same as a table</summary>
        <table>
          <caption>More or fewer right answers per 100 questions than {label(pair.first)} alone</caption>
          <thead>
            <tr>
              <th scope="col">Less sure than</th>
              {lines.map((line) => (
                <th key={line.key} scope="col">
                  {line.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {STEPS.map((s, n) => (
              <tr key={s}>
                <th scope="row">{whole(s)}</th>
                {lines.map((line) => (
                  <td key={line.key}>{signed(line.gains[n] ?? 0)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}

export function Routing() {
  const [chosen, setChosen] = useState(0);
  const pair = results.routes[chosen] ?? results.routes[0];
  const [cutoff, setCutoff] = useState(pair?.cutoff ?? 0.5);
  if (!pair) return null;

  return (
    <section aria-labelledby="routing">
      <h2 id="routing">Does a second opinion help?</h2>
      <p>
        The idea: a cheap model answers first, and passes on only what it’s unsure about. Choose who
        answers first and how sure is sure enough.
      </p>
      <div className="controls">
        <fieldset className="choices">
          <legend>First, then</legend>
          {results.routes.map((option, n) => (
            <label key={option.first}>
              <input
                type="radio"
                name="pair"
                checked={n === chosen}
                onChange={() => {
                  setChosen(n);
                  setCutoff(option.cutoff);
                }}
              />
              <span>
                {label(option.first)}, then {label(option.second)}
              </span>
            </label>
          ))}
        </fieldset>
        <label className="slider">
          <span>
            Pass on when less than <strong>{whole(cutoff)}</strong> sure
            {cutoff === pair.cutoff && ' (the setting used)'}
          </span>
          <input
            type="range"
            min="0"
            max="100"
            step="5"
            value={Math.round(cutoff * 100)}
            aria-valuetext={whole(cutoff)}
            onChange={(event) => {
              setCutoff(Number(event.target.value) / 100);
            }}
          />
        </label>
      </div>
      <div className="card">
        <div className="tiles" aria-live="polite">
          {SETS.map(({ key, name, count }) => {
            const { passed, right } = route(results.sets[key], pair, cutoff);
            const alone = countRight(results.sets[key], pair.first);
            const more = right - alone;
            return (
              <div key={key}>
                <h3>{name}</h3>
                <p className="big">
                  {more === 0 ? 'No change' : `${Math.abs(more)} ${more > 0 ? 'more' : 'fewer'} right`}
                </p>
                <p>
                  {right} of {count} right, {passed} passed on. {label(pair.first)} alone: {alone}.
                </p>
              </div>
            );
          })}
        </div>
        <h3>Right answers gained or lost per 100 questions</h3>
        <Chart pair={pair} cutoff={cutoff} />
      </div>
      <p>
        {pair.first === 'classifier'
          ? 'On the practice questions this looked like a clear win, so the 50% setting was chosen there. On the test it gained nothing. That is why the test questions stayed closed until every setting was fixed.'
          : 'Passing on helps qwen 3B a lot, but it only ever gets as good as qwen 7B, and 7 in 10 questions have to be asked twice. Asking qwen 7B straight away is faster.'}{' '}
        Picking a better cut-off from the test line now would be the same mistake again.
      </p>
    </section>
  );
}
