'use client';
import { useState, useEffect } from 'react';
import { PlayerResponse, OptimizeRequest } from '@/lib/api';
import type { useGameData } from '@/hooks/useGameData';
import { useOptimise } from '@/hooks/useOptimise';
import { PlayerPicker } from '@/components/my-team/PlayerPicker';
import { TeamResult } from '@/components/my-team/TeamResult';
import { TeamSetup } from '@/components/my-team/TeamSetup';

export type PlayerWithLocked = PlayerResponse & { locked: boolean };
export type Settings = {
  horizon: number;        // gameweeks to plan for, 1 to 3
  bank: number;           // in millions
  freeTransfers: number;
  chip: string;           // 'none', or the name that the API uses
};

const LS_SQUAD_KEY = 'fplg_squad';

// Rebuilds the stored squad from the current player list, counting players who have left the game
function readStoredSquad(players: PlayerResponse[]): { squad: PlayerWithLocked[]; removed: number } {
  try {
    const parsed: { opta_code: number; locked: boolean }[] =
      JSON.parse(localStorage.getItem(LS_SQUAD_KEY) ?? '[]');
    const squad = parsed.flatMap(({ opta_code, locked }) => {
      const player = players.find(p => p.opta_code === opta_code);
      return player ? [{ ...player, locked }] : [];
    });
    return { squad, removed: parsed.length - squad.length };
  } catch {
    return { squad: [], removed: 0 };
  }
}

type GameData = ReturnType<typeof useGameData>;

// allPlayers is complete when this mounts, so the stored squad can be read at once
function Team({ data, allPlayers }: { data: GameData; allPlayers: PlayerResponse[] }) {
  const [stored] = useState(() => readStoredSquad(allPlayers));
  const [squad, setSquad] = useState<PlayerWithLocked[]>(stored.squad);
  const [settings, setSettings] = useState<Settings>({ horizon: 2, bank: 0.5, freeTransfers: 1, chip: 'none' });
  const [adding, setAdding] = useState<string | null>(null); // the position that the picker fills

  const playersReady = allPlayers.length > 0;

  const { loading, error, result, run, reset } = useOptimise();
  const canSubmit = playersReady && (squad.length === 0 || squad.length === 15);

  // Persist squad to localStorage
  useEffect(() => {
    if (!playersReady) return;
    localStorage.setItem(LS_SQUAD_KEY, JSON.stringify(
      squad.map(p => ({ opta_code: p.opta_code, locked: p.locked }))
    ));
  }, [squad, playersReady]);

  function handleSelectPlayer(player: PlayerResponse) {
    setSquad(prev => {
      if (prev.some(p => p.opta_code === player.opta_code)) return prev;
      return [...prev, { ...player, locked: false }];
    });
  }

  function handleRemovePlayer(player: PlayerWithLocked) {
    setSquad(prev => prev.filter(p => p.opta_code !== player.opta_code));
    // The button has gone with the player: the focus goes to the place that is now empty
    requestAnimationFrame(() =>
      document.querySelector<HTMLElement>(`[data-empty-slot="${player.position}"]`)?.focus());
  }

  function handleLockPlayer(player: PlayerWithLocked) {
    setSquad(prev => prev.map(p =>
      p.opta_code === player.opta_code ? { ...p, locked: !p.locked } : p
    ));
  }

  function handleOptimize() {
    if (!canSubmit) return;
    const req: OptimizeRequest = {
      existing_squad: squad.length === 0
        ? null
        : squad.map(p => ({ opta_code: p.opta_code, locked: p.locked })),
      chips: {
        wildcard: settings.chip === 'wildcard',
        free_hit: settings.chip === 'free_hit',
        bench_boost: settings.chip === 'bench_boost',
        triple_captain: settings.chip === 'triple_captain',
      },
      bank: settings.bank,
      free_transfers: settings.freeTransfers,
      horizon: settings.horizon,
    };
    run(req);
  }

  function handleBack() {
    reset();
    requestAnimationFrame(() => document.querySelector<HTMLElement>('[data-optimise]')?.focus());
  }

  if (result) {
    return (
      <>
        <h1>My team</h1>
        <TeamResult result={result} chip={settings.chip} allPlayers={allPlayers} onBack={handleBack}/>
      </>
    );
  }

  return (
    <>
      <h1>My team</h1>
      <p>
        <b>My team</b> starts from the 15 players that you own and finds the transfers that are worth making. Add your
        players, or leave the pitch empty to pick a new squad.
      </p>
      <TeamSetup squad={squad} removedCount={stored.removed} gameweek={data.gameweek} onRetryGameweek={data.reloadGameweek}
        firstForecast={data.forecast.status === 'ready' ? data.forecast.data.gameweek_id : null}
        settings={settings} onSettings={change => setSettings(now => ({ ...now, ...change }))}
        loading={loading} error={error} onAdd={setAdding} onLock={handleLockPlayer} onRemove={handleRemovePlayer}
        onClear={() => setSquad([])} onOptimise={handleOptimize}/>

      {adding && (
        <PlayerPicker position={adding} squad={squad} allPlayers={allPlayers} onSelect={handleSelectPlayer}
          onClose={() => setAdding(null)}/>
      )}
    </>
  );
}

export function MyTeam({ data }: { data: GameData }) {
  const { players, reload } = data;
  if (players.status === 'ready') return <Team data={data} allPlayers={players.data}/>;
  return (
    <>
      <h1>My team</h1>
      <div className="status" aria-live="polite">
        {players.status === 'loading'
          ? <b>Loading</b>
          : <><b>No players to show</b><span>{players.message}</span></>}
      </div>
      {players.status === 'error' && (
        <div className="button-row"><button type="button" className="button" onClick={reload}>Try again</button></div>
      )}
    </>
  );
}
