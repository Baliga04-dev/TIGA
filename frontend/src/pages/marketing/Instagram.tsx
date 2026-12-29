import { useCallback, useEffect, useState } from 'react';
import { Notice } from '../../components/ui';
import { api } from '../../services/api';
import type { InstagramDesk } from '../../types';
import { InstagramAccount } from './InstagramAccount';
import { InstagramChats } from './InstagramChats';
import { InstagramPosts } from './InstagramPosts';
import { InstagramShops } from './InstagramShops';
import { errorText } from './shared';

const REFRESH_MS = 60_000;

/** Runs a call that answers with the whole desk, shows what came back, and says so. False when it was refused. */
export type DeskChange = (call: Promise<InstagramDesk>, message?: string) => Promise<string | null>;

/** The owner's Instagram: what waits for an answer, the posts and their pictures, and the twenty first messages. */
export function InstagramPanel({ onToast }: { onToast: (m: string) => void }) {
  const [desk, setDesk] = useState<InstagramDesk | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => api.instagramDesk().then((d) => { setDesk(d); setError(null); }).catch((e) => setError(errorText(e))), []);
  useEffect(() => {
    load();
    const timer = setInterval(() => { if (!document.hidden) load(); }, REFRESH_MS);
    return () => clearInterval(timer);
  }, [load]);

  /** null when it worked, or why it didn't. */
  const change: DeskChange = async (call, message) => {
    try {
      setDesk(await call);
      if (message) onToast(message);
      return null;
    } catch (e) {
      return errorText(e);
    }
  };

  return (
    <div className="space-y-12">
      {error && !desk && <Notice title="Couldn't load your Instagram desk">{error}</Notice>}
      {desk && (
        <>
          <InstagramAccount desk={desk} onChange={change} />
          {desk.account && <InstagramChats desk={desk} onChange={change} />}
          <InstagramPosts desk={desk} onChange={change} />
        </>
      )}
      <InstagramShops onToast={onToast} />
    </div>
  );
}
