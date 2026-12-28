import { useEffect, useState } from 'react';
import { Check, MapPin, Pencil, X } from 'lucide-react';
import { Field } from '../../components/ui';
import { api } from '../../services/api';
import type { OutreachItem } from '../../types';

/**
 * One draft to read, edit, approve or reject. `reading` shows it as the plain text of the mail, with the fields behind
 * "Edit". `onDirty` says when it holds edits that aren't saved yet.
 */
export function DraftRow({ item, why, reading = false, onChanged, onError, onDirty }: {
  item: OutreachItem;
  why?: string;
  reading?: boolean;
  onChanged: () => void;
  onError: (m: string) => void;
  onDirty?: (id: number, dirty: boolean) => void;
}) {
  const [subject, setSubject] = useState(item.subject);
  const [body, setBody] = useState(item.body);
  const [email, setEmail] = useState(item.email);
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState(!reading);
  const dirty = subject !== item.subject || body !== item.body || email !== item.email;
  useEffect(() => {
    onDirty?.(item.id, dirty);
    return () => onDirty?.(item.id, false);
  }, [item.id, dirty, onDirty]);
  // only what changed: a new address alone leaves the words to Nera
  const changes = {
    ...(subject !== item.subject && { subject }), ...(body !== item.body && { body }), ...(email !== item.email && { email }),
  };

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await fn();
      onChanged();
    } catch (e) {
      onError(e instanceof Error ? e.message : 'Something went wrong');
    } finally {
      setBusy(false);
    }
  };

  return (
    <li className="pane rounded-lg p-4">
      <div className="mb-2 flex flex-wrap items-center gap-2 text-sm">
        <span className="font-medium">{item.email}</span>
        {item.company && <span className="text-ink-2">{item.company}</span>}
        {item.followup_n > 0 && <span className="badge badge-blue">follow-up {item.followup_n}</span>}
        {item.parent_id && item.followup_n === 0 && <span className="badge badge-green">answer to their reply</span>}
        {item.warnings && <span className="badge badge-red">{item.warnings}</span>}
      </div>
      {why && <p className="mb-2 text-sm"><span className="font-medium">Why this one:</span> {why}</p>}
      {item.edited_by === 'nera' && item.edit_note && <p className="mb-2 break-words text-sm text-ink-2">{item.edit_note}</p>}
      {item.source_note && <p className="mb-2 text-xs text-ink-3">Address found via: {item.source_note}</p>}
      {item.held && (
        <p className="mb-3 max-w-[62ch] text-sm">
          <span className="font-medium">Held back.</span> This address is only on the map, and addresses like that bounce.
          Call the shop or look at its Instagram or Google page, then confirm the address or type the right one.
        </p>
      )}
      {editing ? (<>
      {!item.parent_id && (
        <Field label={`Send to (${item.company || item.email})`}>
          {(id) => <input id={id} type="email" className="input mb-2" value={email} onChange={(e) => setEmail(e.target.value)} />}
        </Field>
      )}
      <Field label={`Subject for ${item.email}`}>
        {(id) => <input id={id} className="input mb-2" value={subject} onChange={(e) => setSubject(e.target.value)} />}
      </Field>
      <Field label={`Message for ${item.email}`}>
        {(id) => <textarea id={id} className="input min-h-28" value={body} onChange={(e) => setBody(e.target.value)} />}
      </Field>
      </>) : (
        <div className="border-l-2 border-rule pl-4">
          <p className="font-medium [overflow-wrap:anywhere]">{item.subject}</p>
          <p className="mt-2 max-w-[62ch] whitespace-pre-line text-sm leading-relaxed [overflow-wrap:anywhere]">{item.body}</p>
        </div>
      )}
      <p className="mt-1 text-xs text-ink-3">A postal address and a STOP line are added automatically when it is sent.</p>
      <div className="mt-3 flex flex-wrap gap-2">
        {dirty && (
          <button className="btn btn-secondary btn-sm" disabled={busy} onClick={() => act(() => api.editDraft(item.id, changes))}>
            Save changes
          </button>
        )}
        {item.held ? (
          <button className="btn btn-secondary btn-sm" disabled={busy || dirty} onClick={() => act(() => api.confirmAddress(item.id))}>
            <MapPin className="size-4" aria-hidden="true" /> I've checked this address <span className="sr-only">({item.email})</span>
          </button>
        ) : (
          <button className={reading ? 'btn btn-secondary btn-sm' : 'btn btn-success btn-sm'} disabled={busy || dirty} onClick={() => act(() => api.approveDraft(item.id))}>
            <Check className="size-4" aria-hidden="true" /> Approve <span className="sr-only">{item.email}</span>
          </button>
        )}
        {!editing && (
          <button className="btn btn-ghost btn-sm" disabled={busy} onClick={() => setEditing(true)}>
            <Pencil className="size-4" aria-hidden="true" /> Edit <span className="sr-only">the mail to {item.email}</span>
          </button>
        )}
        <button className="btn btn-ghost btn-sm" disabled={busy} onClick={() => act(() => api.rejectDraft(item.id))}>
          <X className="size-4" aria-hidden="true" /> Reject <span className="sr-only">{item.email}</span>
        </button>
      </div>
    </li>
  );
}
