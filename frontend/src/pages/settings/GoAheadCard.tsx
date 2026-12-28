import { useEffect, useState } from 'react';
import { Card, Notice } from '../../components/ui';
import { api } from '../../services/api';
import type { GoAhead } from '../../types';

const STATE: Record<string, string> = {
  approved: 'to be built', in_progress: 'being built', pr_open: 'built, waiting for you to merge', tested: 'merged', done: 'merged',
  rejected: 'rejected',
};

/** Which of the learning bot's suggestions need no yes: small changes to Tiga's own pages and reports. */
export function GoAheadCard() {
  const [info, setInfo] = useState<GoAhead | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.goAhead().then(setInfo).catch((e: Error) => setError(e.message));
  }, []);

  const change = async (on: boolean) => {
    setBusy(true);
    try {
      setInfo(await api.setGoAhead(on));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not change that');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Small improvements">
      {error && <div className="mb-3"><Notice>{error}</Notice></div>}
      {!info && !error && <div aria-busy="true" aria-label="Loading small improvements" className="h-16 animate-pulse rounded bg-wash" />}
      {info && (
        <label className="flex items-start gap-3 text-sm">
          <input type="checkbox" className="mt-1 size-4" checked={info.on} disabled={busy} onChange={(e) => change(e.target.checked)} />
          <span>
            <span className="font-medium">Let small improvements go ahead without asking me</span>
            <span className="mt-1 block text-ink-2">
              Only small changes to Tiga itself. One a night is built and tested, and the daily report tells you. Tiga merges
              it when it only changes what a page or report shows, and it is in use from the next start. A change to how
              shops are found or chosen waits for you to merge. Anything about mail, contacting people, money, prices, your website or
              sign-ins always asks first.
            </span>
          </span>
        </label>
      )}
      {!!info?.items.length && (
        <ul aria-label="Went ahead without asking" className="mt-4 space-y-2 border-t border-rule pt-3 text-sm">
          {info.items.map((item) => (
            <li key={item.id} className="break-words">
              <span className="font-medium">#{item.id} {item.title}</span>
              <span className="text-ink-2">: {STATE[item.status] ?? item.status}</span>
              {item.pr_url && <> <a className="underline" href={item.pr_url} target="_blank" rel="noreferrer">See the change{' '}<span className="sr-only">for #{item.id}</span></a></>}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
