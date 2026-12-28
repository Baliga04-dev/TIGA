import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Modal, Notice } from '../../components/ui';
import { useAction } from '../../hooks/useAction';
import { api } from '../../services/api';
import type { AgentId, Desk, WorkEntry } from '../../types';
import { WorkLog } from './WorkLog';

/** The work you may start by hand, for the agents whose pages already offer it. */
const START: Partial<Record<AgentId, { label: string; run: () => Promise<unknown> }>> = {
  analyst: { label: 'Look for shops now', run: () => api.runAnalyst('collect') },
  nera: { label: 'Read the next mails now', run: () => api.runNera() },
  tester: { label: 'Run the tests now', run: () => api.runAgents() },
};

/** One agent up close: its job, what is waiting for it, and its own log. */
export function DeskDialog({ desk, onClose, onStarted }: { desk: Desk; onClose: () => void; onStarted: () => void }) {
  const [items, setItems] = useState<WorkEntry[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const start = START[desk.id];
  const go = useAction(async () => {
    const work = start!.run();
    window.setTimeout(onStarted, 400);   // the lamp is on by then
    await work;
    onStarted();
  });

  const latest = `${desk.now?.id ?? ''} ${desk.now?.text ?? ''} ${desk.last?.id ?? ''}`;
  useEffect(() => {
    api.getDeskLog(desk.id).then((r) => { setItems(r.items); setError(null); })
      .catch((e) => setError(e instanceof Error ? e.message : "Couldn't load the log"));
  }, [desk.id, latest]);

  return (
    <Modal title={`${desk.name}, ${desk.role.toLowerCase()}`} onClose={onClose}>
      <p className="text-sm text-ink-2">
        {desk.job}. <span lang="kn">{desk.kannada}</span> ({desk.name}) is Kannada for “{desk.meaning}”.
      </p>
      <p className="mt-2 text-sm">{desk.next}</p>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        {start && (
          <button type="button" className="btn btn-primary btn-sm" disabled={go.pending || desk.state === 'working'} onClick={() => go.run()}>
            {go.pending || desk.state === 'working' ? 'Working…' : start.label}
          </button>
        )}
        {desk.pile && <Link to={desk.pile.link} className="text-sm">{desk.pile.count} {desk.pile.label}</Link>}
      </div>
      {go.error && <div className="mt-3"><Notice>{go.error}</Notice></div>}
      <h3 className="mb-1 mt-6 text-sm font-semibold">Log, last two weeks</h3>
      {error ? <Notice>{error}</Notice> : items ? <WorkLog items={items} named={false} /> : <div className="skeleton h-24" aria-hidden="true" />}
    </Modal>
  );
}
