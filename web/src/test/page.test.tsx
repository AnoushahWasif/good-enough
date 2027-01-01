import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { App } from '../App';
import { countRight, gain, percent, range, results, route, signed } from '../scores';

const { tune, test: final } = results.sets;
const pairs = results.routes;

const pair = (n: number) => {
  const found = pairs[n];
  if (!found) throw new Error('no such pair');
  return found;
};

describe('the scores are the ones in the README', () => {
  it.each([
    ['classifier', 161, 335],
    ['lookup', 141, 292],
    ['qwen2.5-coder-7b', 145, 254],
    ['qwen2.5-coder-3b', 119, 179],
  ])('%s', (model, onTune, onTest) => {
    expect([countRight(tune, model), countRight(final, model)]).toEqual([onTune, onTest]);
  });

  it('routes', () => {
    expect(route(tune, pair(0))).toEqual({ passed: 19, right: 171 });
    expect(route(final, pair(0))).toEqual({ passed: 53, right: 334 });
    expect(route(tune, pair(1))).toEqual({ passed: 142, right: 146 });
    expect(route(final, pair(1))).toEqual({ passed: 286, right: 250 });
  });

  it('percentages', () => {
    expect([149, 179, 335].map((n) => percent(n / 400))).toEqual(['37.2%', '44.8%', '83.8%']);
  });

  it('ranges', () => {
    const [low, high] = range(335, 400);
    expect([low.toFixed(3), high.toFixed(3)]).toEqual(['0.798', '0.870']);
    expect(range(0, 251)[0]).toBe(0);
    expect(range(149, 149)[1]).toBe(1);
  });
});

it('passes on nothing at 0% and gives no gain then', () => {
  expect(route(final, pair(0), 0).passed).toBe(0);
  expect(signed(gain(final, pair(0), 0))).toBe('0.0');
  expect(signed(-0.25)).toBe('−0.3');
});

it('counts only the chosen kind of question', async () => {
  render(<App />);
  const top = () => screen.getAllByRole('row')[1];
  expect(top()).toHaveTextContent('Simple classifier83.8%79.8% to 87.0%');
  await userEvent.click(screen.getByRole('radio', { name: 'Only “other”' }));
  expect(screen.getByText(/out of 149 test questions/)).toBeInTheDocument();
  expect(top()).toHaveTextContent('Always “other”100.0%');
});

it('shows what each pair gained, at the setting that was used', async () => {
  render(<App />);
  expect(screen.getByText('10 more right')).toBeInTheDocument();
  expect(screen.getByText('1 fewer right')).toBeInTheDocument();
  await userEvent.click(screen.getByRole('radio', { name: 'qwen 3B, then qwen 7B' }));
  expect(screen.getByText('71 more right')).toBeInTheDocument();
  expect(screen.getByRole('slider')).toHaveValue('45');
});

it('finds questions', async () => {
  render(<App />);
  const list = () => within(screen.getByRole('region', { name: 'Look at the questions' }));
  expect(list().getByRole('status')).toHaveTextContent('65 of 400 questions');
  expect(list().getAllByRole('heading', { level: 3 })).toHaveLength(10);
  await userEvent.click(list().getByRole('button', { name: 'Show 10 more' }));
  expect(list().getAllByRole('heading', { level: 3 })).toHaveLength(20);
  await userEvent.selectOptions(list().getByLabelText('Its answer was'), 'Right or wrong');
  expect(list().getByRole('status')).toHaveTextContent('400 of 400 questions');
  expect(list().getAllByRole('heading', { level: 3 })).toHaveLength(10);
  await userEvent.type(list().getByLabelText('Contains'), 'no such thing at all');
  expect(list().getByRole('status')).toHaveTextContent('No question fits');
  expect(list().queryByRole('button')).not.toBeInTheDocument();
});
