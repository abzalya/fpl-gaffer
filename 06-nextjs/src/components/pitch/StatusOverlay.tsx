'use client';
import React from 'react';

export function StatusOverlay({ status }: { status?: string | null }) {
  if (!status || status === 'a') return null;

  let bg = '#6b7280';
  let label = '–';
  let name = 'Unavailable';

  if (status === 'd') {
    bg = '#d97706';
    label = '?';
    name = 'Doubtful';
  } else if (status === 'i') {
    bg = '#dc2626';
    label = '✕';
    name = 'Injured';
  } else if (status === 's') {
    bg = '#ea580c';
    label = 'S';
    name = 'Suspended';
  } else if (status === 'u' || status === 'n') {
    bg = '#6b7280';
    label = '–';
  }

  return (
    <div role="img" aria-label={name} style={{
      position: 'absolute',
      bottom: -3,
      right: -3,
      width: 14,
      height: 14,
      borderRadius: '50%',
      background: bg,
      border: '1.5px solid rgba(255,255,255,0.7)',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      fontSize: 7,
      fontWeight: 700,
      color: '#fff',
      zIndex: 5,
    }}>
      {label}
    </div>
  );
}
