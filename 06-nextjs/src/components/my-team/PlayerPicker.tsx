'use client';

import { useMemo, useRef, useState } from 'react';
import { Column, SortableTable } from '@/components/identity/SortableTable';
import { useModal } from '@/hooks/useModal';
import { PlayerResponse } from '@/lib/api';
import { AVAILABILITY, cannotPlay, one, PER_CLUB, plays, points, POSITION_NAMES, show, WEEKS } from '@/lib/squad';

// The dialog that fills one empty place in the team
export function PlayerPicker({ position, squad, allPlayers, onSelect, onClose }: {
  position: string;
  squad: PlayerResponse[];
  allPlayers: PlayerResponse[];
  onSelect: (player: PlayerResponse) => void;
  onClose: () => void;
}) {
  const searchRef = useRef<HTMLInputElement>(null);
  const dialogRef = useModal(searchRef, onClose);
  const [search, setSearch] = useState('');
  const title = `Add a ${POSITION_NAMES[position].toLowerCase()}`;

  const rows = useMemo(() => {
    const owned = new Set(squad.map(p => p.opta_code));
    const q = search.trim().toLowerCase();
    return allPlayers.filter(p => p.position === position && !owned.has(p.opta_code)
      && [p.name, p.club, p.club_short].some(text => text.toLowerCase().includes(q)));
  }, [allPlayers, position, search, squad]);

  const columns = useMemo<Column<PlayerResponse>[]>(() => {
    const top = Math.max(1, ...allPlayers.flatMap(p => WEEKS.map((_, w) => points(p, w) ?? 0)));
    return [
      {
        key: 'name', label: 'Player', value: p => p.name,
        cell: p => {
          const fromClub = squad.filter(s => s.club === p.club).length;
          const full = fromClub >= PER_CLUB;
          return (
            <>
              <button type="button" className="link" disabled={full} onClick={() => { onSelect(p); onClose(); }}>
                {p.name}
              </button>
              {p.status && AVAILABILITY[p.status] && <small>{AVAILABILITY[p.status]}</small>}
              {full && <small>{fromClub} from {p.club} already</small>}
            </>
          );
        },
      },
      { key: 'club', label: 'Club', value: p => p.club },
      { key: 'plays', label: 'Plays', value: p => plays(p, 0), cell: p => plays(p, 0, true) },
      { key: 'cost', label: 'Cost', num: true, value: p => p.price, cell: p => one(p.price) },
      ...WEEKS.map((label, w): Column<PlayerResponse> => ({
        key: label, label, num: true, value: p => points(p, w), cell: p => show(points(p, w)),
        shade: p => (points(p, w) ?? 0) / top,
      })),
    ];
  }, [allPlayers, squad, onSelect, onClose]);

  return (
    <div className="dialog-ground" onClick={onClose}>
      <div ref={dialogRef} className="dialog" role="dialog" aria-modal="true" aria-label={title} tabIndex={-1}
        onClick={e => e.stopPropagation()}>
        <h2>{title}</h2>
        <div className="button-row above-pitch">
          <label className="field-row">
            Search
            <input ref={searchRef} className="field" type="search" placeholder="Name or club"
              value={search} onChange={e => setSearch(e.target.value)}/>
          </label>
          <button type="button" className="button" onClick={onClose}>Close</button>
        </div>
        <p className="note">
          {rows.length} players. The number after a match is its difficulty: 1 is easy, 5 is hard. Players who cannot play
          come last.
        </p>
        <div className="dialog-list">
          <SortableTable label={title} columns={columns} rows={rows} rowKey={p => p.opta_code}
            initial={{ key: WEEKS[0], up: false }} isLast={cannotPlay} minWidth={680}/>
        </div>
      </div>
    </div>
  );
}
