import { useEffect, useState } from 'react';

/** GET com cache em memória por URL; mantém o render anterior enquanto carrega. */
const cache = new Map<string, unknown>();

export function useCachedJson<T>(url: string | null) {
  const [data, setData] = useState<T | null>(url ? ((cache.get(url) as T) ?? null) : null);
  const [loading, setLoading] = useState(url ? !cache.has(url) : false);
  const [error, setError] = useState<string | null>(null);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    if (!url) return;
    let alive = true;
    if (cache.has(url) && nonce === 0) {
      setData(cache.get(url) as T);
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    const full = nonce > 0 ? `${url}${url.includes('?') ? '&' : '?'}refresh=true` : url;
    fetch(full)
      .then(async (r) => {
        if (!r.ok) throw new Error((await r.json().catch(() => null))?.detail ?? `HTTP ${r.status}`);
        return r.json() as Promise<T>;
      })
      .then((d) => {
        cache.set(url, d);
        if (alive) setData(d);
      })
      .catch((e) => alive && setError(e.message))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [url, nonce]);

  return { data, loading, error, refresh: () => setNonce((n) => n + 1) };
}
