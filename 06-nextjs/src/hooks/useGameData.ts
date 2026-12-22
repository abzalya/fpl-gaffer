"use client";

import { useState, useEffect } from "react";
import { getPlayers, getNextGameweek, PlayerResponse, GameweekResponse } from "@/lib/api";

type Load<T> =
    | { status: "loading" }
    | { status: "ready"; data: T }
    | { status: "error"; message: string };

const LOADING = { status: "loading" } as const;

function failed(e: unknown): { status: "error"; message: string } {
    return { status: "error", message: e instanceof Error ? e.message : "Loading failed." };
}

// onPlayers must be stable; it runs once per successful load of the player list
export function useGameData(onPlayers: (players: PlayerResponse[]) => void) {
    const [players, setPlayers] = useState<Load<PlayerResponse[]>>(LOADING);
    const [gameweek, setGameweek] = useState<Load<GameweekResponse>>(LOADING);
    const [playersAttempt, setPlayersAttempt] = useState(0);
    const [gameweekAttempt, setGameweekAttempt] = useState(0);

    useEffect(() => {
        let cancelled = false;
        getPlayers().then(
            data => {
                if (cancelled) return;
                setPlayers({ status: "ready", data });
                onPlayers(data);
            },
            e => { if (!cancelled) setPlayers(failed(e)); },
        );
        return () => { cancelled = true; };
    }, [playersAttempt, onPlayers]);

    useEffect(() => {
        let cancelled = false;
        getNextGameweek().then(
            data => { if (!cancelled) setGameweek({ status: "ready", data }); },
            e => { if (!cancelled) setGameweek(failed(e)); },
        );
        return () => { cancelled = true; };
    }, [gameweekAttempt]);

    function reloadGameweek() {
        setGameweek(LOADING);
        setGameweekAttempt(n => n + 1);
    }

    function reload() {
        setPlayers(LOADING);
        setPlayersAttempt(n => n + 1);
        reloadGameweek();
    }

    return { players, gameweek, reload, reloadGameweek };
}
