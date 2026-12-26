"use client";

import { useState } from "react";
import { postOptimize, OptimizeRequest, OptimizeResponse } from "@/lib/api";

export function useOptimise() {
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [result, setResult] = useState<OptimizeResponse | null>(null);

    async function run(req: OptimizeRequest) {
        setLoading(true);
        setError(null);
        try {
            setResult(await postOptimize(req));
        } catch (e) {
            setError(e instanceof Error ? e.message : "Optimisation failed.");
        } finally {
            setLoading(false);
        }
    }

    function reset() {
        setResult(null);
        setError(null);
    }

    return { loading, error, result, run, reset };
}
