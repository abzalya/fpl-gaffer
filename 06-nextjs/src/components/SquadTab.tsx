"use client";

import { Ref, useMemo } from "react";
import { Stepper, Toggle } from "@/components/identity/Controls";
import { Pitch, PitchRow } from "@/components/identity/Pitch";
import { Column, SortableTable } from "@/components/identity/SortableTable";
import { BenchPlayer, PitchPlayer } from "@/components/PlayerButton";
import { PlayerInfobox } from "@/components/PlayerInfobox";
import type { usePick } from "@/hooks/usePick";
import { PlayerResponse } from "@/lib/api";
import {
  Eleven, PER_CLUB, POSITIONS, POSITION_NAMES, SQUAD_COUNTS, WEEKS,
  cost, inWords, mostFromOneClub, one, points, show, threeWeeks,
} from "@/lib/squad";

const WEEK_OPTIONS = WEEKS.map((label, value) => ({ label, value }));
const WEEK_IN_SENTENCE = ["this week", "next week", "the week after"];

type SquadTabProps = {
  players: PlayerResponse[];          // everyone, with the numbers of the last pick
  squad: PlayerResponse[];            // the 15, empty before the first pick
  eleven: Eleven | null;
  pick: ReturnType<typeof usePick>;
  week: number;
  onWeek: (week: number) => void;
  selected: PlayerResponse | null;
  onSelect: (code: number, fromTable?: boolean) => void;
  infoboxRef: Ref<HTMLDivElement>;
  gameweek: number | null;            // number of the first gameweek in the forecast
  forecastDate: string | null;
  error: string | null;
  onRetry: () => void;
};

export function SquadTab({
  players, squad, eleven, pick, week, onWeek, selected, onSelect, infoboxRef, gameweek, forecastDate, error, onRetry,
}: SquadTabProps) {
  const captainCode = eleven?.captain.opta_code;
  const out = pick.picked?.out ?? [];
  const shown = new Set(eleven?.rows.flat().map(p => p.opta_code));

  const columns = useMemo<Column<PlayerResponse>[]>(() => {
    const top = Math.max(1, ...players.flatMap(p => WEEKS.map((_, w) => points(p, w) ?? 0)));
    return [
      {
        key: "name", label: "Player", value: p => p.name,
        cell: p => (
          <>
            <button type="button" className="link" onClick={() => onSelect(p.opta_code, true)}>{p.name}</button>
            {p.opta_code === captainCode && " (c)"}
          </>
        ),
      },
      { key: "position", label: "Position", value: p => POSITIONS.indexOf(p.position), cell: p => POSITION_NAMES[p.position] },
      { key: "club", label: "Club", value: p => p.club },
      { key: "cost", label: "Cost", num: true, value: p => p.price, cell: p => one(p.price) },
      ...WEEKS.map((label, w): Column<PlayerResponse> => ({
        key: label, label, num: true, value: p => points(p, w), cell: p => show(points(p, w)),
        shade: p => (points(p, w) ?? 0) / top,
      })),
    ];
  }, [players, captainCode, onSelect]);

  const byForecast = useMemo(() => [...squad].sort((a, b) => (threeWeeks(b) ?? 0) - (threeWeeks(a) ?? 0)), [squad]);
  const most = mostFromOneClub(squad);

  function role(p: PlayerResponse): string {
    if (p.opta_code === captainCode) return "Yes, captain";
    if (shown.has(p.opta_code)) return "Yes, starts";
    if (squad.some(s => s.opta_code === p.opta_code)) return "Yes, on the bench";
    return out.includes(p.opta_code) ? "No, left out by you" : "No";
  }

  function action(p: PlayerResponse) {
    const code = p.opta_code;
    if (out.includes(code)) return { label: "Bring back", onClick: () => bringBack(code) };
    const label = squad.some(s => s.opta_code === code) ? "Leave out and pick again" : "Leave out";
    return { label, onClick: () => { onSelect(code); pick.leaveOut(code); } };
  }

  function bringBack(code: number, fromList = false) {
    onSelect(code, fromList); // the link in the list goes away, so the focus moves to the infobox
    pick.bringBack(code);
  }

  const status = pick.picking ? "Picking"
    : eleven ? `${one(eleven.points)} points expected ${WEEK_IN_SENTENCE[week]}`
    : error ? "No squad to show" : "Loading";
  const info = error
    ?? (pick.picking ? (eleven ? "The old squad stays until the new one is ready." : "The solver is choosing 15 players.") : pick.note);

  return (
    <>
      <h1>FPL Gaffer</h1>
      <p>
        <b>FPL Gaffer</b> picks a fantasy football squad. It forecasts the points of every player for the next three
        gameweeks, then chooses the best 15 that the rules allow. Change the budget or leave a player out, and it picks
        again.
      </p>
      <div className="columns status-first">
        <div className="main">
          <div className="button-row above-pitch">
            <Toggle label="Gameweek" options={WEEK_OPTIONS} value={week} onChange={onWeek}/>
            <Stepper label="Budget" value={`${one(pick.budget)}m`} less="One million less" more="One million more"
              onLess={() => pick.changeBudget(-1)} onMore={() => pick.changeBudget(1)} disabled={!eleven}/>
          </div>
          <div>
            <Pitch>
              {eleven?.rows.map((row, i) => (
                <PitchRow key={POSITIONS[i]} count={row.length}>
                  {row.map(p => (
                    <PitchPlayer key={p.opta_code} player={p} week={week} captain={p.opta_code === captainCode}
                      pressed={p.opta_code === selected?.opta_code} onClick={() => onSelect(p.opta_code)}/>
                  ))}
                </PitchRow>
              ))}
            </Pitch>
            <div className="bench">
              <b>Bench</b>
              {eleven?.bench.map(p => (
                <BenchPlayer key={p.opta_code} player={p} week={week}
                  pressed={p.opta_code === selected?.opta_code} onClick={() => onSelect(p.opta_code)}/>
              ))}
            </div>
            {eleven && (
              <p className="note">
                The starting eleven for {gameweek === null ? WEEK_IN_SENTENCE[week] : `gameweek ${gameweek + week}`},{" "}
                {eleven.shape}. The captain (c) counts twice.
                {forecastDate && ` The forecast is from ${forecastDate}.`}
              </p>
            )}
          </div>
        </div>
        <div className="side">
          <div className="status" aria-live="polite"><b>{status}</b><span>{info}</span></div>
          {error && <div className="button-row"><button type="button" className="button" onClick={onRetry}>Try again</button></div>}
          {selected && (
            <PlayerInfobox player={selected} players={players} week={week} role={role(selected)}
              action={action(selected)} titleRef={infoboxRef}/>
          )}
          {out.length > 0 && (
            <div className="list-box">
              <div>Left out by you</div>
              <div className="left-out">
                {players.filter(p => out.includes(p.opta_code)).map(p => (
                  <button key={p.opta_code} type="button" className="link" onClick={() => bringBack(p.opta_code, true)}>
                    {p.name}, bring back
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      {eleven && (
        <>
          <h2>Squad</h2>
          <SortableTable label="The 15 players" columns={columns} rows={byForecast} rowKey={p => p.opta_code}
            initial={{ key: "position", up: true }} isMarked={p => p.opta_code === selected?.opta_code} minWidth={640}/>
          <p className="note">Forecast points. A darker cell means more points. Cost is in millions.</p>

          <h2>Rules it must obey</h2>
          <div className="table-scroll">
            <table className="wikitable" style={{ maxWidth: 760 }}>
              <thead>
                <tr>
                  <th scope="col" style={{ width: "44%" }}>Rule</th>
                  <th scope="col" style={{ width: "28%" }}>Limit</th>
                  <th scope="col">This squad</th>
                </tr>
              </thead>
              <tbody>
                <tr><th scope="row">Players</th><td>15</td><td>{squad.length}</td></tr>
                <tr>
                  <th scope="row">Budget</th>
                  <td>Up to {one(pick.picked?.budget ?? pick.budget)}m</td>
                  <td>{one(cost(squad))}m spent</td>
                </tr>
                <tr>
                  <th scope="row">Goalkeepers, defenders, midfielders, forwards</th>
                  <td>{POSITIONS.map(pos => SQUAD_COUNTS[pos]).join(", ")}</td>
                  <td>{POSITIONS.map(pos => squad.filter(p => p.position === pos).length).join(", ")}</td>
                </tr>
                <tr>
                  <th scope="row">Players from one club</th>
                  <td>Up to {PER_CLUB}</td>
                  <td>{most.count}, from {inWords(most.clubs)}</td>
                </tr>
                <tr>
                  <th scope="row">Shape of the eleven</th>
                  <td>1 goalkeeper, 3 to 5 defenders, 2 to 5 midfielders, 1 to 3 forwards</td>
                  <td>{eleven.shape}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}
