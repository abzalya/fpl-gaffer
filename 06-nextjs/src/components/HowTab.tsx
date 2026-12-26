import type { ReactNode } from "react";
import type { SiteAddresses } from "@/lib/sites";

const STEPS: [what: string, tools: string][] = [
  ["Fetch players, prices and results", "Python, the official FPL API"],
  ["Store them", "PostgreSQL, SQLAlchemy"],
  ["Build the features", "dbt"],
  ["Train the models and test them", "scikit-learn, XGBoost"],
  ["Forecast the next three gameweeks", "Python"],
  ["Pick the squad", "Constrained optimisation: PuLP, CBC solver"],
  ["Serve the result to this page", "FastAPI, Next.js"],
];

// The word alone, if the site has no address
function To({ site, path, children }: { site: string | undefined; path: string; children: ReactNode }) {
  return site ? <a href={site + path}>{children}</a> : children;
}

export function HowTab({ sites, playerCount }: { sites: SiteAddresses; playerCount: number }) {
  return (
    <>
      <h1>How FPL Gaffer works</h1>
      <aside className="infobox right" aria-label="Facts about FPL Gaffer">
        <div className="infobox-title">FPL Gaffer</div>
        <table>
          <tbody>
            <tr><th scope="row">Written by</th><td><To site={sites.portfolio} path="/cv">Abzal Amirbay</To></td></tr>
            <tr><th scope="row">Started</th><td>2026</td></tr>
            <tr><th scope="row">Written in</th><td>Python, SQL, TypeScript</td></tr>
            <tr><th scope="row">Reads</th><td>The official FPL API</td></tr>
            {playerCount > 0 && <tr><th scope="row">Players</th><td>{playerCount}</td></tr>}
            <tr><th scope="row">Looks ahead</th><td>Three gameweeks</td></tr>
            <tr><th scope="row">Runs</th><td>One command, once a week</td></tr>
          </tbody>
        </table>
      </aside>
      <p>
        <b>Fantasy Premier League</b> gives every manager the same budget and the same rules. That makes it two problems.
        The first is a forecast: how many points will each player score? The second is a choice: which 15 players make the
        most of that forecast without breaking a rule?
      </p>

      <h2>The forecast</h2>
      <p>
        Each player has a history of gameweeks. The pipeline turns that history into rolling averages, lags and form over
        recent weeks. A model then forecasts one, two and three gameweeks ahead, for one match at a time. Fixed rules do
        the rest: no match is worth nothing, two matches in a gameweek are worth 1.8, and a doubtful player gets only a
        part of his points for the next gameweek.
      </p>
      <p>
        The tests go forward in time. The model trains on past weeks and is marked on the week that follows, so it never
        sees the answers early.
      </p>

      <h2>The choice</h2>
      <p>
        A squad is 15 yes or no decisions with limits on money, positions and clubs. A solver finds the combination with
        the most forecast points. The first gameweek counts in full, the second for 0.8 and the third for 0.6, because a
        forecast gets worse with distance. The best eleven of the 15 start, and the highest forecast is captain, because a
        captain scores double. The bench is cheap on purpose.
      </p>
      <p>
        For a team that you already have, a transfer must bring more than 2 points before the solver makes it. That saves
        transfers. It is not shown to win points.
      </p>

      <h2>How good it is</h2>
      <p>
        I replayed 47 past gameweeks with simulated managers who follow this program. They scored 1.5 points a gameweek
        more than the average manager. The 95% interval goes from 1.4 below to 4.5 above, so the lead is not proven.
        Picking the players with the most points in the last three gameweeks scored 8.8 below the average manager.
      </p>
      <p>
        The replay had no chips and no injury news, which makes it harder than the real game. Each manager started in
        mid-season with a free choice of squad, which makes it easier.
      </p>

      <h2>Step by step</h2>
      <div className="table-scroll">
        <table className="wikitable" style={{ minWidth: 520 }}>
          <thead>
            <tr>
              <th scope="col" className="num" style={{ width: "8%" }}>Step</th>
              <th scope="col" style={{ width: "50%" }}>What happens</th>
              <th scope="col">Built with</th>
            </tr>
          </thead>
          <tbody>
            {STEPS.map(([what, tools], i) => (
              <tr key={what}><td className="num">{i + 1}</td><th scope="row">{what}</th><td>{tools}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="note">
        One command a week runs steps 1, 2, 3 and 5. I train a new model by hand, and it replaces the old one only if it
        passes fixed rules.
      </p>

      <h2>See also</h2>
      <ul>
        <li><To site={sites.chess} path="/">Nomad</To>, a chess engine that also works something out</li>
        <li><To site={sites.chess} path="/">Echo</To>, a chess bot that copies how I play</li>
      </ul>
    </>
  );
}
