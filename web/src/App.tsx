import { Browser } from './Browser';
import { Models } from './Models';
import { Routing } from './Routing';

const REPO = 'https://github.com/AnoushahWasif/good-enough';

export function App() {
  return (
    <>
      <header>
        <p className="quiet">good-enough</p>
        <h1>Do you need an AI model for this?</h1>
        <p className="lead">
          The job: read the description of a new security hole and name the type of weakness. On 400
          questions, a simple classifier that counts words was right <strong>83.8%</strong> of the
          time. The better of two small AI models got <strong>63.5%</strong>, and took about three
          seconds per question instead of a few milliseconds.
        </p>
      </header>
      <main>
        <Models />
        <Routing />
        <Browser />
        <section aria-labelledby="limits">
          <h2 id="limits">What this doesn’t show</h2>
          <ul>
            <li>It’s one job. Another one can come out differently.</li>
            <li>
              Only two small AI models were tested, and without any examples. Bigger ones may well do
              better.
            </li>
            <li>
              The official answers aren’t perfect. Two official sources agreed on 95.4% of 1,931
              older holes.
            </li>
            <li>
              The times come from different machines: the classifier ran on a laptop, the AI models on
              a GitHub machine without a graphics card.
            </li>
          </ul>
        </section>
      </main>
      <footer>
        <p>
          All questions were published in December 2026, after the models had finished learning.
          Every answer is saved, and this page works the scores out from them.{' '}
          <a href={REPO}>Code, data and method on GitHub</a>. Descriptions come from the{' '}
          <a href="https://nvd.nist.gov/">NVD</a>, which doesn’t endorse this page.
        </p>
      </footer>
    </>
  );
}
