import { useEffect, useState } from 'react';
import type { ClimateHealthAnalysis, Disease } from '../types/climateHealth';

/** Análise chuva × casos (cache em memória por doença; mantém o render anterior ao recarregar). */
const cache = new Map<Disease, ClimateHealthAnalysis>();

export function useClimateHealth(disease: Disease) {
  const [data, setData] = useState<ClimateHealthAnalysis | null>(cache.get(disease) ?? null);
  const [loading, setLoading] = useState(!cache.has(disease));
  const [error, setError] = useState<string | null>(null);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError(null);
    const refresh = nonce > 0 ? '?refresh=true' : '';
    fetch(`/api/v1/climate-health/${disease}${refresh}`)
      .then(async (r) => {
        if (!r.ok) throw new Error((await r.json().catch(() => null))?.detail ?? `HTTP ${r.status}`);
        return r.json() as Promise<ClimateHealthAnalysis>;
      })
      .then((d) => {
        cache.set(disease, d);
        if (alive) setData(d);
      })
      .catch((e) => alive && setError(e.message))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [disease, nonce]);

  // Mantém o render anterior (outra doença) enquanto carrega, sem "pular" layout
  const shown = data && (data.disease === disease || loading) ? data : null;
  return { data: shown, loading, error, refresh: () => setNonce((n) => n + 1) };
}

