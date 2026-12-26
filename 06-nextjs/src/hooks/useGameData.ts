"use client";

import { useState, useEffect } from "react";
import { getForecast, getNextGameweek, getPlayers, ForecastResponse, GameweekResponse, PlayerResponse } from "@/lib/api";

export type Load<T> =
    | { status: "loading" }
    | { status: "ready"; data: T }
    | { status: "error"; message: string };

const LOADING = { status: "loading" } as const;

function failed(e: unknown): { status: "error"; message: string } {
    return { status: "error", message: e instanceof Error ? e.message : "Loading failed." };
}

// Loads once, and again after each reload()
function useLoad<T>(get: () => Promise<T>): [Load<T>, () => void] {
    const [state, setState] = useState<Load<T>>(LOADING);
    const [attempt, setAttempt] = useState(0);

    useEffect(() => {
        let cancelled = false;
        get().then(
            data => { if (!cancelled) setState({ status: "ready", data }); },
            e => { if (!cancelled) setState(failed(e)); },
        );
        return () => { cancelled = true; };
    }, [get, attempt]);

    function reload() {
        setState(LOADING);
        setAttempt(n => n + 1);
    }

    return [state, reload];
}

export function useGameData() {
    const [players, reloadPlayers] = useLoad<PlayerResponse[]>(getPlayers);
    const [gameweek, reloadGameweek] = useLoad<GameweekResponse>(getNextGameweek);
    const [forecast, reloadForecast] = useLoad<ForecastResponse>(getForecast);

    function reload() {
        reloadPlayers();
        reloadGameweek();
        reloadForecast();
    }

    return { players, gameweek, forecast, reload, reloadGameweek };
}
