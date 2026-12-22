'use client';
import { useState, useEffect, useMemo, useCallback } from 'react';
import { PlayerResponse, OptimizeRequest } from '@/lib/api';
import { useGameData } from '@/hooks/useGameData';
import { LoadState } from '@/components/LoadState';
import { useOptimise } from '@/hooks/useOptimise';
import { ThemeProvider } from '@/contexts/ThemeContext';
import { useTheme } from '@/contexts/ThemeContext';
import { Header } from '@/components/Header';
import { Pitch } from '@/components/pitch/Pitch';
import { SetupSidebar } from '@/components/sidebar/SetupSidebar';
import { ResultsSidebar } from '@/components/sidebar/ResultsSidebar';
import { PlayerPicker } from '@/components/PlayerPicker';
import { AboutModal } from '@/components/AboutModal';

export type PlayerWithLocked = PlayerResponse & { locked: boolean };

const LS_SQUAD_KEY = 'fplg_squad';
const NO_PLAYERS: PlayerResponse[] = [];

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

function AppShell() {
  const theme = useTheme();

  const [phase, setPhase] = useState<'setup' | 'results'>('setup');
  const [squad, setSquad] = useState<PlayerWithLocked[]>([]);
  const [horizon, setHorizon] = useState<1 | 2 | 3>(2);
  const [bank, setBank] = useState(0.5);
  const [freeTransfers, setFreeTransfers] = useState(1);
  const [chip, setChip] = useState<string | null>(null);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [pickerPosition, setPickerPosition] = useState<string | null>(null);
  const [aboutOpen, setAboutOpen] = useState(false);

  const [restored, setRestored] = useState(false);
  const [removedCount, setRemovedCount] = useState(0);

  // Restore the stored squad at the moment the player list arrives
  const restoreSquad = useCallback((players: PlayerResponse[]) => {
    if (players.length === 0) return;
    const stored = readStoredSquad(players);
    setSquad(stored.squad);
    setRemovedCount(stored.removed);
    setRestored(true);
  }, []);

  const data = useGameData(restoreSquad);
  const playersReady = data.players.status === 'ready';
  const allPlayers = data.players.status === 'ready' ? data.players.data : NO_PLAYERS;
  const gameweek = data.gameweek.status === 'ready' ? data.gameweek.data : null;

  const { loading, error, result, run, reset } = useOptimise(allPlayers);
  const canSubmit = playersReady && (squad.length === 0 || squad.length === 15);

  // Persist squad to localStorage (only after restoring, so the stored squad is not overwritten)
  useEffect(() => {
    if (!restored) return;
    localStorage.setItem(LS_SQUAD_KEY, JSON.stringify(
      squad.map(p => ({ opta_code: p.opta_code, locked: p.locked }))
    ));
  }, [squad, restored]);

  const clubCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const p of squad) counts[p.club_short] = (counts[p.club_short] ?? 0) + 1;
    return counts;
  }, [squad]);

  const squadValue = useMemo(
    () => squad.reduce((sum, p) => sum + p.price, 0),
    [squad]
  );

  function handleSlotClick(pos: string) {
    setPickerPosition(pos);
    setPickerOpen(true);
  }

  function handleSelectPlayer(player: PlayerResponse) {
    setSquad(prev => {
      if (prev.some(p => p.opta_code === player.opta_code)) return prev;
      return [...prev, { ...player, locked: false }];
    });
  }

  function handleRemovePlayer(player: PlayerWithLocked) {
    setSquad(prev => prev.filter(p => p.opta_code !== player.opta_code));
  }

  function handleLockPlayer(player: PlayerWithLocked) {
    setSquad(prev => prev.map(p =>
      p.opta_code === player.opta_code ? { ...p, locked: !p.locked } : p
    ));
  }

  async function handleOptimize() {
    if (!canSubmit) return;
    const req: OptimizeRequest = {
      existing_squad: squad.length === 0
        ? null
        : squad.map(p => ({ opta_code: p.opta_code, locked: p.locked })),
      chips: {
        wildcard: chip === 'wildcard',
        free_hit: chip === 'free_hit',
        bench_boost: chip === 'bench_boost',
        triple_captain: chip === 'triple_captain',
      },
      bank,
      free_transfers: freeTransfers,
      horizon,
    };
    const ok = await run(req);
    if (ok) setPhase('results');
  }

  function handleBack() {
    reset();
    setPhase('setup');
  }

  const displaySquad = phase === 'results' && result
    ? result.squad
    : squad;

  const transfersIn = result?.transfersIn ?? [];
  const transfersOut = result?.transfersOut ?? [];

  return (
    <div style={{
      display: 'flex',
      flexDirection: 'column',
      height: '100vh',
      background: theme.bg0,
      overflow: 'hidden',
      fontFamily: 'var(--font-dm-sans), system-ui, sans-serif',
    }}>
      <Header
        gameweek={gameweek}
        gameweekError={data.gameweek.status === 'error' ? data.gameweek.message : undefined}
        onRetryGameweek={data.reloadGameweek}
        onAbout={() => setAboutOpen(true)}
      />

      <div style={{ flex: 1, display: 'flex', overflow: 'hidden' }}>
        {/* 70% pitch area */}
        <div style={{
          flex: '0 0 70%',
          overflowY: 'auto',
          borderRight: `1px solid ${theme.border}`,
          display: 'flex',
          alignItems: 'flex-start',
          justifyContent: 'center',
          padding: '16px 12px 24px',
          position: 'relative',
        }}>
          {playersReady ? (
            <div className="fade-in">
              <Pitch
                squad={displaySquad as Parameters<typeof Pitch>[0]['squad']}
                onSlotClick={phase === 'setup' ? handleSlotClick : undefined}
                onRemovePlayer={phase === 'setup' ? (p) => handleRemovePlayer(p as PlayerWithLocked) : undefined}
                onLockPlayer={phase === 'setup' ? (p) => handleLockPlayer(p as PlayerWithLocked) : undefined}
                resultsMode={phase === 'results'}
                transfersIn={transfersIn}
                transfersOut={transfersOut}
                horizon={phase === 'results' && result ? result.raw.horizon : horizon}
                clubCounts={phase === 'setup' ? clubCounts : undefined}
              />
            </div>
          ) : (
            <LoadState
              error={data.players.status === 'error' ? data.players.message : undefined}
              onRetry={data.reload}
            />
          )}
          {/* Loading overlay — blocks interaction while optimiser runs */}
          {loading && (
            <div style={{
              position: 'absolute',
              inset: 0,
              background: 'rgba(0,0,0,0.18)',
              backdropFilter: 'blur(1px)',
              zIndex: 20,
              pointerEvents: 'all',
              cursor: 'not-allowed',
            }}/>
          )}
        </div>

        {/* 30% sidebar */}
        <div style={{
          flex: '0 0 30%',
          overflowY: 'auto',
          background: theme.sidebarBg,
        }}>
          {phase === 'setup' ? (
            <SetupSidebar
              gameweek={gameweek}
              horizon={horizon}
              bank={bank}
              freeTransfers={freeTransfers}
              chip={chip}
              squadCount={squad.length}
              squadValue={squadValue}
              playersReady={playersReady}
              canSubmit={canSubmit}
              removedCount={removedCount}
              onClearSquad={() => setSquad([])}
              loading={loading}
              error={error}
              onHorizon={setHorizon}
              onBank={setBank}
              onFreeTransfers={setFreeTransfers}
              onChip={setChip}
              onOptimise={handleOptimize}
            />
          ) : result ? (
            <ResultsSidebar
              result={result.raw}
              chip={result.chip}
              allPlayers={allPlayers}
              gameweek={gameweek}
              onBack={handleBack}
            />
          ) : null}
        </div>
      </div>

      {aboutOpen && <AboutModal onClose={() => setAboutOpen(false)}/>}

      {pickerOpen && (
        <PlayerPicker
          filterPosition={pickerPosition}
          currentSquad={squad}
          allPlayers={allPlayers}
          clubCounts={clubCounts}
          onSelect={handleSelectPlayer}
          onClose={() => setPickerOpen(false)}
        />
      )}
    </div>
  );
}

export default function Home() {
  return (
    <ThemeProvider bgBase="#f5f0e8" accentGreen="#c2410c" accentPurple="#92400e">
      <AppShell/>
    </ThemeProvider>
  );
}
