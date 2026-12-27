import { useCallback, useState } from 'react';
import { Check } from 'lucide-react';
import { api } from '../../services/api';
import type { OutreachItem } from '../../types';
import { DraftRow } from './DraftRow';

const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/**
 * The few drafts worth reading today. "Approve all" sits below the last one, so it is reached after they were on
 * screen, asks once more, and sends what was shown: a mail that changed in the meantime is not approved.
 */
export function TodaysFive({ best, waiting, approved, cap, onShowAll, onChanged, onDone, onError }: {
  best: { draft: OutreachItem; why: string }[];
  waiting: number;
  approved: number;
  cap: number;
  onShowAll: () => void;
  onChanged: () => void;
  onDone: (message: string) => void;
  onError: (message: string) => void;
}) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [unsaved, setUnsaved] = useState<number[]>([]);
  const onDirty = useCallback((id: number, dirty: boolean) => {
    setUnsaved((ids) => (ids.includes(id) === dirty ? ids : dirty ? [...ids, id] : ids.filter((x) => x !== id)));
  }, []);

  const approveAll = async () => {
    setBusy(true);
    try {
      const out = await api.approveSeen(best.map(({ draft }) => ({ id: draft.id, updated_at: draft.updated_at })));
      onDone(`Approved ${count(out.approved, 'mail')}.${out.changed ? ` ${out.changed} changed since you read ${out.changed === 1 ? 'it' : 'them'}, so read ${out.changed === 1 ? 'it' : 'them'} again.` : ''}`);
    } catch (e) {
      onError(e instanceof Error ? e.message : 'Something went wrong');
    } finally {
      setBusy(false);
      setAsking(false);
    }
  };

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-[52ch]">
          <h3 className="font-semibold">Today's {best.length}</h3>
          <p className="mt-0.5 text-sm text-ink-2">
            The strongest of the {waiting} drafts. First mails were checked against the shop's website, and addresses nobody
            has confirmed are left out.{approved > 0 && ` ${count(approved, 'approved mail')} ${approved === 1 ? 'is' : 'are'} already waiting, and up to ${cap} go out a day.`}
          </p>
        </div>
        <button className="btn btn-ghost btn-sm" onClick={onShowAll}>Show all {waiting}</button>
      </div>
      <ul className="space-y-4">
        {best.map(({ draft, why }) => (
          <DraftRow key={`${draft.id}-${draft.updated_at}`} item={draft} why={why} onChanged={onChanged} onError={onError} onDirty={onDirty} />
        ))}
      </ul>
      {best.length > 1 && (
        <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-rule pt-4 text-sm">
          {unsaved.length > 0 ? (
            <p className="text-ink-2">Save your changes first, then you can approve all {best.length}.</p>
          ) : asking ? (
            <>
              <span>Approve these {best.length} as you see them? They go out one at a time, within the daily limit.</span>
              <button className="btn btn-success btn-sm" disabled={busy} onClick={approveAll}>Yes, approve {best.length}</button>
              <button className="btn btn-ghost btn-sm" disabled={busy} onClick={() => setAsking(false)}>Cancel</button>
            </>
          ) : (
            <button className="btn btn-success btn-sm" onClick={() => setAsking(true)}>
              <Check className="size-4" aria-hidden="true" /> Approve all {best.length}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
