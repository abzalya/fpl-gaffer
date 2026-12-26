'use client';

import { useMemo, useState } from 'react';
import { Toggle } from '@/components/identity/Controls';
import { Pitch, PitchRow } from '@/components/identity/Pitch';
import { Column, SortableTable } from '@/components/identity/SortableTable';
import { BenchPlayer, PitchPlayer } from '@/components/PlayerButton';
import { PlayerInfobox } from '@/components/PlayerInfobox';
import type { OptimizeResponse, PlayerResponse, TransferResponse } from '@/lib/api';
import { AVAILABILITY, cost, inWords, one, plays, points, POSITION_NAMES, POSITIONS, show, WEEKS, withSquad } from '@/lib/squad';

function byPosition(transfers: TransferResponse[]): TransferResponse[] {
  return [...transfers].sort((a, b) => POSITIONS.indexOf(a.position) - POSITIONS.indexOf(b.position));
}

export function TeamResult({ result, chip, allPlayers, onBack }: {
  result: OptimizeResponse;
  chip: string;                     // the chip of this request
  allPlayers: PlayerResponse[];
  onBack: () => void;
}) {
  const [week, setWeek] = useState(0);
  const { horizon } = result;
  const answer = result.squad.squad;
  const players = useMemo(() => withSquad(allPlayers, answer), [allPlayers, answer]);
  const squad = answer.flatMap(s => players.find(p => p.opta_code === s.opta_code) ?? []);
  const starts = new Set(answer.filter(s => s.is_starter !== false).map(s => s.opta_code));
  const captain = squad.find(p => answer.some(s => s.opta_code === p.opta_code && s.is_captain)) ?? squad[0];
  const [chosen, setChosen] = useState(captain.opta_code);
  const selected = squad.find(p => p.opta_code === chosen) ?? captain;

  const starters = squad.filter(p => starts.has(p.opta_code));
  const bench = squad.filter(p => !starts.has(p.opta_code))
    .sort((a, b) => Number(b.position === 'GKP') - Number(a.position === 'GKP'));
  const rows = POSITIONS.map(position => starters.filter(p => p.position === position));

  // Triple Captain counts in the first gameweek only
  const captainCounts = (w: number) => (chip === 'triple_captain' && w === 0 ? 3 : 2);
  const times = (w: number) => (captainCounts(w) === 3 ? 'three times' : 'twice');
  const captainPoints = (w: number) => (points(captain, w) ?? 0) * captainCounts(w);
  const weeks = WEEKS.slice(0, horizon).map((label, w) => ({
    label, w, gameweek: answer[0]?.expected_pts[w]?.gw,
    total: starters.reduce((sum, p) => sum + (points(p, w) ?? 0), 0) + captainPoints(w) - (points(captain, w) ?? 0),
  }));
  const total = weeks.reduce((sum, w) => sum + w.total, 0);

  // null for a squad picked from nothing. By position, so that each row of the table is a real swap
  const cameIn = byPosition(result.transfers_in?.transfers ?? []);
  const wentOut = byPosition(result.transfers_out?.transfers ?? []);
  const isNew = new Set(cameIn.map(t => t.opta_code));
  const net = cost(cameIn) - cost(wentOut);
  const transfers = result.transfers_in === null ? 'A new squad of 15.'
    : cameIn.length === 0 ? 'Keep your squad. No transfer gains enough points to be worth making.'
    : `In: ${inWords(cameIn.map(t => t.name))}. Out: ${inWords(wentOut.map(t => t.name))}.`;

  const notes = (p: PlayerResponse) => [
    isNew.has(p.opta_code) && 'New', p.status && AVAILABILITY[p.status],
  ].filter(note => typeof note === 'string');
  const buttonProps = (p: PlayerResponse) => ({
    player: p, week, captain: p === captain, notes: notes(p), pressed: p === selected,
    onClick: () => setChosen(p.opta_code),
  });

  const top = Math.max(1, ...allPlayers.flatMap(p => WEEKS.map((_, w) => points(p, w) ?? 0)));
  const columns: Column<PlayerResponse>[] = [
    {
      key: 'name', label: 'Player', value: p => p.name,
      cell: p => (
        <>
          <button type="button" className="link" onClick={() => setChosen(p.opta_code)}>{p.name}</button>
          {p === captain && ' (c)'}
          {isNew.has(p.opta_code) && <small>New</small>}
        </>
      ),
    },
    { key: 'position', label: 'Position', value: p => POSITIONS.indexOf(p.position), cell: p => POSITION_NAMES[p.position] },
    { key: 'club', label: 'Club', value: p => p.club },
    { key: 'place', label: 'Place', value: p => (starts.has(p.opta_code) ? 0 : 1), cell: p => (starts.has(p.opta_code) ? 'Starts' : 'Bench') },
    { key: 'cost', label: 'Cost', num: true, value: p => p.price, cell: p => one(p.price) },
    ...WEEKS.slice(0, horizon).map((label, w): Column<PlayerResponse> => ({
      key: label, label, num: true, value: p => points(p, w), shade: p => (points(p, w) ?? 0) / top,
      cell: p => <>{show(points(p, w))}<br/><span className="match">{plays(p, w, true)}</span></>,
    })),
  ];

  return (
    <>
      <div className="columns status-first">
        <div className="main">
          <div className="button-row above-pitch">
            {horizon > 1 && (
              <Toggle label="Gameweek" value={week} onChange={setWeek}
                options={weeks.map(({ label, w }) => ({ label, value: w }))}/>
            )}
            <button type="button" className="button" onClick={onBack} autoFocus>Back to my team</button>
          </div>
          <div>
            <Pitch>
              {rows.map((row, i) => (
                <PitchRow key={POSITIONS[i]} count={row.length}>
                  {row.map(p => <PitchPlayer key={p.opta_code} {...buttonProps(p)}/>)}
                </PitchRow>
              ))}
            </Pitch>
            {bench.length > 0 && (
              <div className="bench">
                <b>Bench</b>
                {bench.map(p => <BenchPlayer key={p.opta_code} {...buttonProps(p)}/>)}
              </div>
            )}
            <p className="note">
              {bench.length > 0
                ? `The starting eleven, ${rows.slice(1).map(row => row.length).join('-')}.`
                : 'Bench Boost: all 15 players count.'}
              {' '}The captain (c) counts {times(week)}.
            </p>
          </div>
        </div>
        <div className="side">
          <div className="status" aria-live="polite">
            <b>{one(total)} points expected in {horizon === 1 ? 'one gameweek' : `${horizon} gameweeks`}</b>
            <span>{transfers} Solver: {result.status.toLowerCase()}, in {result.solve_time_ms} ms.</span>
          </div>
          <PlayerInfobox player={selected} players={players} week={week}
            role={selected === captain ? 'Yes, captain' : starts.has(selected.opta_code) ? 'Yes, starts' : 'Yes, on the bench'}/>
        </div>
      </div>

      {cameIn.length > 0 && (
        <>
          <h2>Transfers</h2>
          <div className="table-scroll">
            <table className="wikitable" style={{ maxWidth: 760 }}>
              <thead>
                <tr>
                  <th scope="col">Out</th><th scope="col" className="num">Sold for</th>
                  <th scope="col">In</th><th scope="col" className="num">Bought for</th>
                </tr>
              </thead>
              <tbody>
                {cameIn.map((t, i) => (
                  <tr key={t.opta_code}>
                    <th scope="row">{wentOut[i]?.name}</th><td className="num">{wentOut[i] && one(wentOut[i].price)}</td>
                    <td><b>{t.name}</b></td><td className="num">{one(t.price)}</td>
                  </tr>
                ))}
                <tr>
                  <th scope="row">Total</th><td className="num">{one(cost(wentOut))}</td>
                  <td>{one(Math.abs(net))}m {net > 0 ? 'spent' : 'saved'}</td><td className="num">{one(cost(cameIn))}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </>
      )}

      <h2>Expected points</h2>
      <div className="table-scroll">
        <table className="wikitable" style={{ maxWidth: 760, minWidth: 520 }}>
          <thead>
            <tr>
              <th scope="col">Gameweek</th><th scope="col" className="num">Points</th><th scope="col">Captain</th>
              <th scope="col">Plays</th><th scope="col" className="num">Points as captain</th>
            </tr>
          </thead>
          <tbody>
            {weeks.map(({ label, w, gameweek, total }) => (
              <tr key={label}>
                <th scope="row">{gameweek ? `Gameweek ${gameweek}` : label}</th><td className="num">{one(total)}</td>
                <td>{captain.name}, {times(w)}</td><td>{plays(captain, w)}</td>
                <td className="num">{one(captainPoints(w))}</td>
              </tr>
            ))}
            {horizon > 1 && (
              <tr><th scope="row">Total</th><td className="num"><b>{one(total)}</b></td><td/><td/><td/></tr>
            )}
          </tbody>
        </table>
      </div>

      <h2>Squad</h2>
      <SortableTable label="The squad after the transfers" columns={columns} rows={squad} rowKey={p => p.opta_code}
        initial={{ key: 'position', up: true }} isMarked={p => p === selected} minWidth={640}/>
      <p className="note">
        Forecast points. A darker cell means more points. The number after a match is its difficulty: 1 is easy, 5 is hard.
        Cost is in millions.
      </p>
    </>
  );
}
