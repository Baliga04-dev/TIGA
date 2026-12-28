import { cn, formatRelativeTime } from '../../lib/utils';
import type { Desk as DeskData, DeskState } from '../../types';
import { Bench } from './Bench';

const STATE: Record<DeskState, string> = { working: 'Working', idle: 'Idle', paused: 'Paused', off: 'Off' };

/** How long the work in hand has taken, by the server's clock. */
function elapsed(from: string, to: string): string {
  const s = Math.max(0, Math.round((new Date(to).getTime() - new Date(from).getTime()) / 1000));
  return s < 60 ? `${s} s` : s < 3600 ? `${Math.floor(s / 60)} min` : `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`;
}

/** The last 24 hours as a minute track: a tall blue index for each hour the agent worked in. */
function DayTrack({ hours }: { hours: number[] }) {
  const worked = hours.filter(Boolean).length;
  return (
    <div className="flex h-4 items-end justify-between" role="img"
      aria-label={worked ? `Worked in ${worked} of the last 24 hours` : 'No work in the last 24 hours'}>
      {hours.map((n, i) => (
        <span key={i} className={cn('w-[3px] rounded-[1px]', n ? 'h-4 bg-pen' : 'h-1.5 bg-ink-3/40')} />
      ))}
    </div>
  );
}

export function Desk({ desk, at, known, onOpen }: {
  desk: DeskData;
  at: string;
  /** false while Tiga can't be reached: the lamp goes out, because nobody can say what the agent is doing */
  known: boolean;
  onOpen: () => void;
}) {
  const working = known && desk.state === 'working';
  const state = known ? desk.state : 'idle';
  return (
    <li className={cn('pane isolate flex flex-col overflow-hidden rounded-xl', working && 'desk-lit')}>
      <div className="vitrine">
        <Bench agent={desk.id} state={state} pile={desk.pile?.count ?? 0} />
      </div>
      <div className="flex flex-1 flex-col px-4 pb-4">
        <h3 className="nameplate">
          <button type="button" onClick={onOpen} className="after:absolute after:inset-0 after:z-[2] after:rounded-xl focus-visible:outline-none focus-visible:after:outline focus-visible:after:outline-2 focus-visible:after:-outline-offset-4 focus-visible:after:outline-pen">
            {desk.name} <span lang="kn" className="text-[0.8em] font-normal">{desk.kannada}</span>
          </button>
        </h3>
        <p className="mt-2 flex items-center justify-between gap-2 text-sm">
          <span className="text-ink-2">{desk.role}</span>
          <span className={cn('inline-flex items-center gap-1.5 font-medium', working ? 'text-pen' : 'text-ink-3')}>
            <span aria-hidden="true" className={cn('desk-dot', working && 'desk-dot-lit')} />
            {known ? STATE[desk.state] : 'Unknown'}
          </span>
        </p>
        <p className={cn('mt-2 line-clamp-3 min-h-[2.9rem] text-sm leading-snug', working ? 'font-medium text-ink' : 'text-ink-2')}>
          {working && desk.now ? (
            <>{desk.now.text} <span className="whitespace-nowrap font-normal text-ink-3">for {elapsed(desk.now.started_at, at)}</span></>
          ) : desk.last ? (
            <>
              {!desk.last.ok && <span className="font-medium text-flag">Didn't work: </span>}
              {desk.last.text} <span className="whitespace-nowrap text-ink-3">{formatRelativeTime(desk.last.ended_at || desk.last.started_at)}</span>
            </>
          ) : 'Nothing on record yet.'}
        </p>
        <div className="mt-auto pt-3">
          <DayTrack hours={desk.hours} />
          <p className="mt-2 flex justify-between gap-2 text-xs text-ink-3">
            <span>{desk.done_today} done today</span>
            {desk.pile && <span className={cn(desk.pile.count > 0 && 'text-ink-2')}>{desk.pile.count} {desk.pile.label}</span>}
          </p>
          <p className="mt-2 min-h-[2.6rem] border-t border-rule pt-2 text-xs text-ink-2">{desk.next}</p>
        </div>
      </div>
    </li>
  );
}
