import { cn } from '../../lib/utils';
import type { WorkEntry } from '../../types';

const today = (d: Date) => d.toDateString() === new Date().toDateString();
const when = (iso: string) => {
  const d = new Date(iso);
  const clock = d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  return today(d) ? clock : `${d.toLocaleDateString([], { day: 'numeric', month: 'short' })}, ${clock}`;
};

/** What was done and when, newest first. Work still in hand is at the top until it ends. */
export function WorkLog({ items, named = true }: { items: WorkEntry[]; named?: boolean }) {
  if (items.length === 0) return <p className="text-sm text-ink-2">Nothing on record yet.</p>;
  return (
    <ol className="divide-y divide-rule text-sm">
      {items.map((e) => (
        <li key={e.id} className="grid grid-cols-[7.5rem_1fr] gap-x-3 py-1.5">
          <time dateTime={e.started_at} className="tabular-nums text-ink-3">{when(e.started_at)}</time>
          <span className={cn(!e.ok && 'text-flag')}>
            {named && <span className="font-medium text-ink">{e.name}: </span>}
            {e.text}
            {e.working && <span className="text-ink-3"> (now)</span>}
          </span>
        </li>
      ))}
    </ol>
  );
}
