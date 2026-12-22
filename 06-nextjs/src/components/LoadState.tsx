'use client';
import React from 'react';
import { useTheme } from '@/contexts/ThemeContext';

// Stands in for the pitch while the player list is loading, or when it failed to load
export function LoadState({ error, onRetry }: { error?: string; onRetry: () => void }) {
  const theme = useTheme();

  return (
    <div
      role={error ? 'alert' : 'status'}
      style={{
        alignSelf: 'center',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        gap: 12,
        maxWidth: 360,
        padding: '20px 24px',
        borderRadius: 10,
        background: error ? theme.dangerBg : theme.bg1,
        border: `1px solid ${error ? `${theme.danger}44` : theme.border}`,
        textAlign: 'center',
        fontSize: 13,
        fontWeight: 600,
        color: error ? theme.danger : theme.text2,
      }}
    >
      {error ? (
        <>
          <span>{error}</span>
          <button
            onClick={onRetry}
            style={{
              padding: '7px 14px',
              borderRadius: 6,
              border: 'none',
              background: theme.accent,
              color: theme.btnText,
              fontSize: 12,
              fontWeight: 700,
              cursor: 'pointer',
            }}
          >
            Try again
          </button>
        </>
      ) : (
        <>
          <div style={{
            width: 18, height: 18,
            border: `2px solid ${theme.border}`,
            borderTopColor: theme.accent,
            borderRadius: '50%',
            animation: 'spin 0.7s linear infinite',
          }}/>
          <span>Loading players…</span>
        </>
      )}
    </div>
  );
}
