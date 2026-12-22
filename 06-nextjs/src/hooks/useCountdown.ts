"use client";

import { useState, useEffect } from "react";

function format(deadline: string, now: number): string {
    if (!deadline) return "";
    const diff = new Date(deadline).getTime() - now;
    if (diff <= 0) return "Deadline passed";
    const d = Math.floor(diff / 86400000);
    const h = Math.floor((diff % 86400000) / 3600000);
    const m = Math.floor((diff % 3600000) / 60000);
    return `${d}d ${h}h ${m}m`;
}

export function useCountdown(deadline: string): string {
    const [now, setNow] = useState(() => Date.now());

    useEffect(() => {
        const id = setInterval(() => setNow(Date.now()), 60000);
        return () => clearInterval(id);
    }, []);

    return format(deadline, now);
}
