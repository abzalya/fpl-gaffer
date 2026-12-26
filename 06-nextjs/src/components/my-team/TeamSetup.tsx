'use client';

import type { CSSProperties } from 'react';
import { Stepper, Toggle } from '@/components/identity/Controls';
import { Pitch, PitchRow } from '@/components/identity/Pitch';
import { Shirt } from '@/components/identity/Shirt';
import type { PlayerWithLocked, Settings } from '@/components/my-team/MyTeam';
import { useCountdown } from '@/hooks/useCountdown';
import type { Load } from '@/hooks/useGameData';
import type { GameweekResponse } from '@/lib/api';
import { kitOf } from '@/lib/kits';
import { AVAILABILITY, cost, one, PER_CLUB, plays, POSITION_NAMES, POSITIONS, SQUAD_COUNTS } from '@/lib/squad';

const HORIZONS = [
  { value: 1, label: '1 week' }, { value: 2, label: '2 weeks' }, { value: 3, label: '3 weeks' },
];
const CHIPS = [
  { value: 'none', label: 'No chip' },
  { value: 'wildcard', label: 'Wildcard' },
  { value: 'free_hit', label: 'Free Hit' },
  { value: 'bench_boost', label: 'Bench Boost' },
  { value: 'triple_captain', label: 'Triple Captain' },
];
const MOST_FREE_TRANSFERS = 5;

function gameweeks(first: number, count: number): string {
  return count === 1 ? `Gameweek ${first}.` : `Gameweeks ${first} to ${first + count - 1}.`;
}

function Place({ player, fromClub, onLock, onRemove }: {
  player: PlayerWithLocked;
  fromClub: number;
  onLock: () => void;
  onRemove: () => void;
}) {
  const lock = player.locked ? 'Unlock' : 'Lock';
  return (
    <div className="player place">
      <Shirt kit={kitOf(player.club_short, player.position)}/>
      <div className="label">
        <b>{player.name}</b>
        <small>{one(player.price)}m</small>
        <small>{plays(player, 0, true)}</small>
        {player.locked && <small>Locked</small>}
        {player.status && AVAILABILITY[player.status] && <small>{AVAILABILITY[player.status]}</small>}
        {fromClub > PER_CLUB && <small>{fromClub} from {player.club}</small>}
        <div className="place-actions">
          <button type="button" className="link" aria-label={`${lock} ${player.name}`} onClick={onLock}>{lock}</button>
          <button type="button" className="link" aria-label={`Remove ${player.name}`} onClick={onRemove}>Remove</button>
        </div>
      </div>
    </div>
  );
}

export function TeamSetup({
  squad, removedCount, gameweek, firstForecast, onRetryGameweek, settings, onSettings, loading, error, onAdd, onLock, onRemove, onClear,
  onOptimise,
}: {
  squad: PlayerWithLocked[];
  removedCount: number;           // saved players who are not in the game any more
  gameweek: Load<GameweekResponse>;
  firstForecast: number | null;   // number of the first gameweek in the forecast
  onRetryGameweek: () => void;
  settings: Settings;
  onSettings: (change: Partial<Settings>) => void;
  loading: boolean;
  error: string | null;
  onAdd: (position: string) => void;
  onLock: (player: PlayerWithLocked) => void;
  onRemove: (player: PlayerWithLocked) => void;
  onClear: () => void;
  onOptimise: () => void;
}) {
  const next = gameweek.status === 'ready' ? gameweek.data : null;
  const countdown = useCountdown(next?.deadline ?? '');
  const { horizon, bank, freeTransfers, chip } = settings;
  const missing = 15 - squad.length;
  const canOptimise = squad.length === 0 || missing === 0;

  const state = loading ? 'Picking' : error ? 'No squad came back' : `${squad.length} of 15 players`;
  const reason = loading ? 'The solver is working on your team.'
    : error ? error
    : squad.length === 0 ? 'Add the players that you own, or pick a new squad from nothing.'
    : missing > 0 ? `Add ${missing} more player${missing === 1 ? '' : 's'}, or clear the squad to pick a new one.`
    : 'Ready. A locked player stays in the team.';

  return (
    <div className="columns">
      <div className="main" inert={loading}>
        <Pitch>
          {POSITIONS.map(position => {
            const players = squad.filter(p => p.position === position);
            const empty = Math.max(0, SQUAD_COUNTS[position] - players.length);
            const name = POSITION_NAMES[position].toLowerCase();
            return (
              <PitchRow key={position} count={players.length + empty}>
                {players.map(p => (
                  <Place key={p.opta_code} player={p} fromClub={squad.filter(s => s.club === p.club).length}
                    onLock={() => onLock(p)} onRemove={() => onRemove(p)}/>
                ))}
                {Array.from({ length: empty }, (_, i) => (
                  <button key={i} type="button" className="player" data-empty-slot={position} onClick={() => onAdd(position)}>
                    <Shirt kit={{ kit: 'plain', a: 'var(--empty)', b: '' }}/>
                    <span className="label"><span>Add a {name}</span></span>
                  </button>
                ))}
              </PitchRow>
            );
          })}
        </Pitch>
        <p className="note">
          The number after a match is its difficulty: 1 is easy, 5 is hard. This browser keeps your team.
          {removedCount === 1 && ' 1 saved player is not in the game any more and was removed.'}
          {removedCount > 1 && ` ${removedCount} saved players are not in the game any more and were removed.`}
        </p>
      </div>
      <div className="side">
        <div className="status" id="team-status" aria-live="polite"><b>{state}</b><span>{reason}</span></div>
        <div className="button-row">
          <button type="button" className="button" data-optimise aria-disabled={loading || !canOptimise}
            aria-describedby="team-status" onClick={() => { if (!loading && canOptimise) onOptimise(); }}>
            Optimise squad
          </button>
          {squad.length > 0 && !loading && (
            <button type="button" className="button" onClick={onClear}>Clear squad</button>
          )}
        </div>
        <div className="settings" inert={loading}>
          <div>
            <b>Plan for</b>
            <Toggle label="Plan for" options={HORIZONS} value={horizon} onChange={value => onSettings({ horizon: value })}/>
            {firstForecast !== null && <span className="note">{gameweeks(firstForecast, horizon)}</span>}
          </div>
          <div>
            <b>Chip</b>
            <Toggle label="Chip" options={CHIPS} value={chip} onChange={value => onSettings({ chip: value })}/>
          </div>
          <div>
            <Stepper label="Free transfers" value={String(freeTransfers)} less="Fewer free transfers" more="More free transfers"
              onLess={() => onSettings({ freeTransfers: Math.max(0, freeTransfers - 1) })}
              onMore={() => onSettings({ freeTransfers: Math.min(MOST_FREE_TRANSFERS, freeTransfers + 1) })}/>
            <span className="note" aria-live="polite">
              {freeTransfers === 0 && 'Each transfer costs 4 points.'}
              {freeTransfers === MOST_FREE_TRANSFERS && 'The rules stop at five.'}
            </span>
          </div>
          <label className="field-row">
            In the bank
            <input className="field" type="number" step={0.1} min={0} max={20} value={bank}
              onChange={e => onSettings({ bank: parseFloat(e.target.value) || 0 })}/>
            million
          </label>
        </div>
        <aside className="infobox" aria-label="Facts about my team">
          <div className="infobox-title">My team</div>
          <table>
            <tbody>
              <tr>
                <th scope="row">Gameweek</th>
                <td>{next ? next.name : gameweek.status === 'error' ? 'Not available' : 'Loading'}</td>
              </tr>
              <tr>
                <th scope="row">Deadline</th>
                <td>
                  {gameweek.status === 'error'
                    ? <button type="button" className="link" title={gameweek.message} onClick={onRetryGameweek}>Try again</button>
                    : countdown}
                </td>
              </tr>
              <tr>
                <th scope="row">Players</th>
                <td>
                  <span className="bar on" style={{ '--v': `${squad.length / 15 * 100}%` } as CSSProperties}>
                    {squad.length} of 15
                  </span>
                </td>
              </tr>
              <tr><th scope="row">Squad value</th><td>{one(cost(squad))}m</td></tr>
              <tr><th scope="row">In the bank</th><td>{one(bank)}m</td></tr>
            </tbody>
          </table>
        </aside>
      </div>
    </div>
  );
}
