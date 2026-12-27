import { useState, type FormEvent } from 'react';
import { ExternalLink, Loader2 } from 'lucide-react';
import { Field, Modal } from '../../components/ui';
import { api } from '../../services/api';
import type { HoursVerdict, RouteStop } from '../../types';
import { errorText } from './shared';

const VERDICTS: [HoursVerdict, string][] = [
  ['right', 'They match'],
  ['wrong', "They don't match"],
  ['missing', 'No hours on Google'],
];

/** What the owner saw on Google Maps and on the board at the door. Wrong hours become the first line on the audit sheet. */
export function HoursDialog({ stop, onClose, onSaved }: { stop: RouteStop; onClose: () => void; onSaved: (m: string) => void }) {
  const [verdict, setVerdict] = useState<HoursVerdict | ''>(stop.hours?.verdict ?? '');
  const [listed, setListed] = useState(stop.hours?.listed ?? '');
  const [actual, setActual] = useState(stop.hours?.actual ?? '');
  const [holidaysMissing, setHolidaysMissing] = useState(stop.hours?.holidays_missing ?? false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (!verdict) { setError('Say whether the hours match.'); return; }
    setBusy(true);
    try {
      await api.saveHours(stop.id, { verdict, listed, actual, holidays_missing: holidaysMissing });
      onSaved(verdict === 'right' ? `Hours saved for ${stop.name}.` : `Saved. The hours now lead ${stop.name}'s audit sheet.`);
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  };

  return (
    <Modal title={`Google hours: ${stop.name}`} onClose={onClose}>
      <form onSubmit={save} className="space-y-4">
        <p className="text-sm text-ink-2">
          Look at the shop on Google Maps, then at the board on its door.{' '}
          <a href={stop.maps_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1">
            Open it on Google Maps <ExternalLink className="size-3.5" aria-hidden="true" />
          </a>
        </p>
        <fieldset>
          <legend className="label">The hours on Google and at the door</legend>
          <div className="mt-1 flex flex-wrap gap-2">
            {VERDICTS.map(([value, label]) => (
              <label key={value} className={`btn btn-sm cursor-pointer has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-pen ${verdict === value ? 'btn-primary' : 'btn-secondary'}`}>
                <input type="radio" name="verdict" value={value} checked={verdict === value} onChange={() => setVerdict(value)} className="sr-only" />
                {label}
              </label>
            ))}
          </div>
        </fieldset>
        {verdict === 'wrong' && (
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Google says">{(id) => <input id={id} className="input" value={listed} onChange={(e) => setListed(e.target.value)} placeholder="9 am to 7 pm" maxLength={80} />}</Field>
            <Field label="The board says">{(id) => <input id={id} className="input" value={actual} onChange={(e) => setActual(e.target.value)} placeholder="9 am to 10 pm" maxLength={80} />}</Field>
          </div>
        )}
        {verdict !== '' && verdict !== 'missing' && (
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" className="mt-1" checked={holidaysMissing} onChange={(e) => setHolidaysMissing(e.target.checked)} />
            Google shows no holiday hours for a festival that's close.
          </label>
        )}
        {error && <p role="alert" className="text-sm text-flag">{error}</p>}
        <button className="btn btn-primary" disabled={busy}>{busy && <Loader2 className="size-4 animate-spin" aria-hidden="true" />} Save the hours</button>
      </form>
    </Modal>
  );
}
