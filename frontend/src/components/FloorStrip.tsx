import { Link } from 'react-router-dom';
import { useFloor } from '../hooks/useFloor';
import { cn, formatRelativeTime } from '../lib/utils';

/** The desks in one line, for the dashboard: whose lamp is on, and what they are doing or did last. */
export function FloorStrip() {
  const { floor, error } = useFloor();
  if (!floor || error) return null;   // the briefing above already says when Tiga can't be reached
  const working = floor.desks.filter((d) => d.state === 'working');
  const last = floor.log.find((e) => !e.working);
  return (
    <section aria-label="Your agents" className="pane mb-6 rounded-xl px-5 py-4">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
        <h2 className="text-sm font-semibold">Your agents</h2>
        <ul className="flex flex-1 flex-wrap gap-x-5 gap-y-1.5 text-sm">
          {floor.desks.map((d) => (
            <li key={d.id} className={cn('inline-flex items-center gap-1.5', d.state === 'working' ? 'font-medium text-ink' : 'text-ink-3')}>
              <span aria-hidden="true" className={cn('desk-dot', d.state === 'working' && 'desk-dot-lit')} />
              {d.name}
              <span className="sr-only">{d.state}</span>
            </li>
          ))}
        </ul>
        <Link to="/agents" className="text-sm">See their desks</Link>
      </div>
      <p className="mt-2 text-sm text-ink-2">
        {working.length > 0
          ? working.map((d) => `${d.name}: ${d.now?.text}`).join('. ')
          : last ? <>Nobody is working this minute. Last: {last.name}, {last.text.charAt(0).toLowerCase() + last.text.slice(1)}, {formatRelativeTime(last.ended_at || last.started_at)}.</>
            : 'Nobody is working this minute.'}
      </p>
    </section>
  );
}
