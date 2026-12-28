import { useCallback, useEffect, useState } from 'react';
import { api } from '../services/api';
import type { FloorState } from '../types';

const EVERY_MS = 3000;

/** The desks, looked at again every three seconds while the page is on screen. `error` is set while Tiga can't be
 * reached: then nobody may be shown as working, because nobody knows. */
export function useFloor() {
  const [floor, setFloor] = useState<FloorState | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setFloor(await api.getFloor());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't look at the desks");
    }
  }, []);

  useEffect(() => {
    let timer = 0;
    let stopped = false;
    const look = async () => {
      if (!document.hidden) await refresh();
      if (!stopped) timer = window.setTimeout(look, EVERY_MS);
    };
    look();
    const back = () => { if (!document.hidden) refresh(); };
    document.addEventListener('visibilitychange', back);
    return () => {
      stopped = true;
      window.clearTimeout(timer);
      document.removeEventListener('visibilitychange', back);
    };
  }, [refresh]);

  return { floor, error, refresh };
}
