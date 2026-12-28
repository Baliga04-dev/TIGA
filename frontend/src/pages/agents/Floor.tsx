import { useState } from 'react';
import { Card, Notice } from '../../components/ui';
import { useFloor } from '../../hooks/useFloor';
import type { AgentId } from '../../types';
import { BenchMetals } from './Bench';
import { Desk } from './Desk';
import { DeskDialog } from './DeskDialog';
import { WorkLog } from './WorkLog';

const TEAMS = [
  { id: 'clients', title: 'Finding clients', about: 'Left to right, the way a mail is made. Nothing goes out until you approve it.' },
  { id: 'tiga', title: 'Keeping Tiga running', about: 'Ideas, changes, tests and the daily report.' },
] as const;
const SHORT_LOG = 8;
/** "Disha, Nera and Satya" */
const list = (names: string[]) => names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;

/** Every agent at its own desk. A lamp is on only while that agent's code is running; the rest say when they are back. */
export function Floor() {
  const { floor, error, refresh } = useFloor();
  const [open, setOpen] = useState<AgentId | null>(null);
  const [all, setAll] = useState(false);

  if (!floor) {
    return error
      ? <div className="mb-10"><Notice title="Can't see the desks">{error}</Notice></div>
      : <div className="mb-10 grid gap-5 sm:grid-cols-2 xl:grid-cols-4" aria-hidden="true">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton h-80 rounded-xl" />)}</div>;
  }

  const working = floor.desks.filter((d) => d.state === 'working');
  const opened = floor.desks.find((d) => d.id === open);
  return (
    <section aria-label="The desks" className="mb-12">
      <BenchMetals />
      {error && <div className="mb-5"><Notice title="Lost sight of the desks">{error} The lamps are out until Tiga answers again.</Notice></div>}
      <p className="mb-6 text-lg">
        {error ? 'Nobody can say who is working right now.'
          : working.length === 0 ? 'Nobody is working this minute. Each desk says when its agent is back.'
            : <><b className="font-semibold">{list(working.map((d) => d.name))}</b> {working.length === 1 ? 'is' : 'are'} working right now.</>}
      </p>
      {TEAMS.map((team) => (
        <div key={team.id} className="mb-8">
          <h2 className="text-base font-semibold">{team.title}</h2>
          <p className="mb-3 text-sm text-ink-2">{team.about}</p>
          <ul className="grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
            {floor.desks.filter((d) => d.team === team.id).map((d) => (
              <Desk key={d.id} desk={d} at={floor.at} known={!error} onOpen={() => setOpen(d.id)} />
            ))}
          </ul>
        </div>
      ))}
      <Card title="What they did" raised>
        <WorkLog items={all ? floor.log : floor.log.slice(0, SHORT_LOG)} />
        {floor.log.length > SHORT_LOG && (
          <button type="button" className="btn btn-ghost btn-sm mt-2" onClick={() => setAll(!all)}>{all ? 'Show less' : 'Show more'}</button>
        )}
      </Card>
      {opened && <DeskDialog desk={opened} onClose={() => setOpen(null)} onStarted={refresh} />}
    </section>
  );
}
