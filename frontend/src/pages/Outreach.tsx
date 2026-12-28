import { useCallback, useEffect, useState } from 'react';
import { Loader2, Mail, RefreshCw, Search, Send, Sparkles, Undo2 } from 'lucide-react';
import { PageHeader, Card, Notice, Field, Toast } from '../components/ui';
import { api } from '../services/api';
import { useAction } from '../hooks/useAction';
import { cn } from '../lib/utils';
import type { Batch, FoundLead, NewDraft, OutreachItem, OutreachStatus, Scorecard, TodaysPick } from '../types';
import { Batches } from './outreach/Batches';
import { DraftRow } from './outreach/DraftRow';
import { Sources } from './outreach/Sources';
import { TodaysFive } from './outreach/TodaysFive';

const STATUS_BADGE: Record<OutreachStatus, string> = {
  drafted: 'badge-amber', approved: 'badge-blue', sent: 'badge-gray', replied: 'badge-blue',
  interested: 'badge-green', declined: 'badge-gray', unsubscribed: 'badge-red', bounced: 'badge-red', rejected: 'badge-gray',
};

const EMPTY_DRAFT: NewDraft = { email: '', company: '', subject: '', body: '', source_note: '', lead_url: '' };

function ScorecardStrip({ card }: { card: Scorecard }) {
  const cells: [string, number | string][] = [
    ['Sent today', `${card.sent_today} / ${card.daily_cap}`],
    ['Sent this week', card.sent_week],
    ['Replies', card.replies],
    ['Interested', card.interested],
    ['Declined', card.declined],
    ['Unsubscribed', card.unsubscribed],
    ['Awaiting you', card.awaiting_approval],
  ];
  return (
    <dl aria-label="Outreach scorecard" className="mb-8 grid grid-cols-2 pane strip overflow-hidden rounded-lg sm:grid-cols-4 lg:grid-cols-7">
      {cells.map(([label, value]) => (
        <div key={label} className="p-3">
          <dt className="text-xs text-ink-2">{label}</dt>
          <dd className="figure text-2xl">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Outreach() {
  const [items, setItems] = useState<OutreachItem[]>([]);
  const [card, setCard] = useState<Scorecard | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [topics, setTopics] = useState('startup raises seed, website redesign, hiring web developer');
  const [draft, setDraft] = useState<NewDraft>(EMPTY_DRAFT);
  const [activeLead, setActiveLead] = useState<FoundLead | null>(null);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [niche, setNiche] = useState<string | null>(null);
  const [connector, setConnector] = useState<{ enabled: boolean; halted: string } | null>(null);
  const [unread, setUnread] = useState(0);
  const [picks, setPicks] = useState<TodaysPick[]>([]);
  const [showAll, setShowAll] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const [list, score, groups, relay, today] = await Promise.all([
        api.listOutreach(), api.getScorecard(), api.listBatches(), api.connectorStatus(),
        api.todaysDrafts().then((t) => t.items).catch(() => []),   // without it the page lists every draft, as before
      ]);
      setItems(list.items);
      setPicks(today);
      setCard(score.scorecard);
      setBatches(groups.items);
      setConnector(relay);
      setLoadError(null);
      api.neraStatus().then((n) => setUnread(n.waiting)).catch(() => setUnread(0));
    } catch (e) {
      setLoadError(e instanceof Error ? e.message : 'Failed to load outreach');
    }
  }, []);
  useEffect(() => { refresh(); }, [refresh]);

  const find = useAction(() => api.findLeads(topics.split(',').map((t) => t.trim()).filter(Boolean)));
  const create = useAction(async () => {
    await api.createDraft(draft);
    setDraft(EMPTY_DRAFT);
    await refresh();
    setToast('Draft saved. Review it below, then approve.');
  });
  const autoWrite = useAction(async () => {
    await api.autoDraft({
      email: draft.email, company: draft.company, source_note: draft.source_note, lead_url: draft.lead_url,
      lead_title: activeLead?.title ?? '', signals: activeLead?.signals ?? [],
    });
    setDraft(EMPTY_DRAFT);
    setActiveLead(null);
    await refresh();
    setToast('Draft written. Read it below, edit if you like, then approve.');
  });
  const send = useAction(async () => {
    const { sent } = await api.sendNext();
    await refresh();
    setToast(sent ? `Sent to ${sent.email}` : 'Nothing sent: no approved mail, or a limit applies (hours, daily cap, gap).');
  });
  const replies = useAction(async () => {
    const { changed } = await api.checkReplies();
    await refresh();
    setToast(changed ? `${changed} conversation${changed === 1 ? '' : 's'} updated` : 'No new replies');
  });
  const takeBack = useAction(async (id: number) => {
    await api.takeBack(id);
    await refresh();
    setToast('Taken back. It waits as a draft again.');
  });
  const resume = useAction(async () => {
    await api.resumeConnector();
    await refresh();
    setToast('Sending resumed.');
  });
  const followups = useAction(async () => {
    const { drafts } = await api.draftFollowups();
    await refresh();
    setToast(drafts.length ? `${drafts.length} follow-up draft${drafts.length === 1 ? '' : 's'} ready to review` : 'No follow-ups due');
  });

  const nera = useAction(async () => {
    const { read, waiting, error } = await api.runNera();
    await refresh();
    setToast(error ? `Nera read ${read} and stopped: ${error}` : `Nera read ${read} draft${read === 1 ? '' : 's'}, ${waiting} to go.`);
  });

  const startDraftFrom = (lead: FoundLead) => {
    setActiveLead(lead);
    setDraft({ ...EMPTY_DRAFT, lead_url: lead.url, subject: '', body: '', source_note: `${lead.source}: ${lead.title}` });
    setToast('Lead selected. Add the contact email you found on their own site, then let Tiga write the email.');
  };

  const drafts = items.filter((i) => i.status === 'drafted');
  const inBatch = batches.find((b) => b.niche === niche)?.draft_ids;
  const shownDrafts = inBatch ? drafts.filter((d) => inBatch.includes(d.id)) : drafts;
  const approved = items.filter((i) => i.status === 'approved');
  const history = items.filter((i) => !['drafted', 'approved'].includes(i.status)).reverse();
  const best = picks.flatMap((p) => { const draft = drafts.find((d) => d.id === p.id); return draft ? [{ draft, why: p.why }] : []; });
  const narrowed = best.length > 0 && !showAll;
  const heldBack = drafts.filter((d) => d.held).length;
  const limitFull = best.length === 0 && drafts.length > 0 && card !== null && approved.length >= card.daily_cap;
  const failure = loadError ?? actionError;

  return (
    <>
      <PageHeader
        title="Outreach"
        description="Find leads, write the email, approve it, and track every reply. Nothing is sent until you approve it."
      />
      {failure && <div className="mb-6"><Notice title="Something went wrong">{failure}</Notice></div>}
      {connector?.enabled && connector.halted && (
        <div className="mb-6">
          <Notice title="Sending is halted" action={
            <button className="btn btn-secondary btn-sm" disabled={resume.pending} onClick={() => resume.run()}>Resume sending</button>
          }>
            {connector.halted}. If that mail did go out, reject it here first so it isn't sent twice.
          </Notice>
        </div>
      )}
      {connector?.enabled && !connector.halted && (
        <div className="mb-6">
          <Notice tone="info">
            Approved mail goes out by itself through Claude's Gmail connector: weekdays 2:30–10:30 pm, a few minutes
            apart, up to the daily cap. Replies are read every two hours.
          </Notice>
        </div>
      )}
      {card?.cap_note && <div className="mb-6"><Notice tone="info" title="The daily limit is on hold">{card.cap_note}</Notice></div>}
      {card && <ScorecardStrip card={card} />}

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-2">
        <div className="space-y-8">
          <Card title="Find leads">
            <Field label="Topics (comma separated)">
              {(id) => <input id={id} className="input" value={topics} onChange={(e) => setTopics(e.target.value)} />}
            </Field>
            <button className="btn btn-primary mt-3" onClick={() => find.run()} disabled={find.pending}>
              {find.pending ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : <Search className="size-4" aria-hidden="true" />}
              Find leads
            </button>
            {find.error && <div className="mt-3"><Notice>{find.error}</Notice></div>}
            {find.result && find.result.errors.length > 0 && (
              <p className="mt-3 text-sm text-ink-2">Some sources failed: {find.result.errors.join(', ')}</p>
            )}
            {find.result && find.result.leads.length === 0 && !find.error && (
              <p className="mt-3 text-sm text-ink-2">No buying signals found. Try different topics.</p>
            )}
            <ul className="mt-4 space-y-3">
              {find.result?.leads.map((lead) => (
                <li key={lead.url} className="flex items-start justify-between gap-3 text-sm">
                  <div>
                    <a href={lead.url} target="_blank" rel="noopener noreferrer" className="font-medium text-pen underline">{lead.title}</a>
                    <p className="text-xs text-ink-3">{lead.source} · {lead.signals.join(', ')} · score {lead.score}</p>
                  </div>
                  <button className="btn btn-secondary btn-sm shrink-0" onClick={() => startDraftFrom(lead)}>Draft email</button>
                </li>
              ))}
            </ul>
          </Card>

          <Card title="New email" raised>
            <form
              className="space-y-3"
              onSubmit={(e) => { e.preventDefault(); create.run(); }}
            >
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <Field label="Contact email">
                  {(id) => <input id={id} type="email" required className="input" value={draft.email} onChange={(e) => setDraft({ ...draft, email: e.target.value })} />}
                </Field>
                <Field label="Company">
                  {(id) => <input id={id} className="input" value={draft.company} onChange={(e) => setDraft({ ...draft, company: e.target.value })} />}
                </Field>
              </div>
              <Field label="Where you found this address" hint="Kept as your record of the source.">
                {(id) => <input id={id} className="input" value={draft.source_note} onChange={(e) => setDraft({ ...draft, source_note: e.target.value })} />}
              </Field>
              <button type="button" className="btn btn-primary" disabled={autoWrite.pending || !draft.email} onClick={() => autoWrite.run()}>
                {autoWrite.pending ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : <Sparkles className="size-4" aria-hidden="true" />}
                Write it for me
              </button>
              {autoWrite.error && <Notice>{autoWrite.error}</Notice>}
              <p className="text-xs text-ink-3">Or write it yourself:</p>
              <Field label="Subject">
                {(id) => <input id={id} required={false} className="input" value={draft.subject} onChange={(e) => setDraft({ ...draft, subject: e.target.value })} />}
              </Field>
              <Field label="Message">
                {(id) => <textarea id={id} className="input min-h-28" value={draft.body} onChange={(e) => setDraft({ ...draft, body: e.target.value })} />}
              </Field>
              <button className="btn btn-primary" type="submit" disabled={create.pending}>
                {create.pending ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : <Mail className="size-4" aria-hidden="true" />}
                Save draft
              </button>
              {create.error && <Notice>{create.error}</Notice>}
            </form>
          </Card>
        </div>

        <div className="space-y-8">
          <Card
            title={`Waiting for your approval (${drafts.length - heldBack})`}
            action={
              <button className="btn btn-secondary btn-sm" onClick={() => followups.run()} disabled={followups.pending}>
                <RefreshCw className="size-4" aria-hidden="true" /> Draft follow-ups
              </button>
            }
          >
            {followups.error && <Notice>{followups.error}</Notice>}
            {unread > 0 && (
              <div className="mb-4">
                <Notice tone="info" action={
                  <button className="btn btn-secondary btn-sm shrink-0" onClick={() => nera.run()} disabled={nera.pending}>
                    {nera.pending ? 'Reading… (a few minutes)' : 'Read the next 8 now'}
                  </button>
                }>
                  Nera, the mail editor, still has {unread} draft{unread === 1 ? '' : 's'} to check against the shop's website and
                  rewrite. It works through them by itself. It never approves or sends.
                </Notice>
              </div>
            )}
            {nera.error && <div className="mb-4"><Notice>{nera.error}</Notice></div>}
            {limitFull && (
              <div className="mb-4">
                <Notice tone="info">
                  {approved.length} approved mails already fill today's limit of {card.daily_cap}, so there is nothing more to approve today.
                </Notice>
              </div>
            )}
            {narrowed ? (
              <TodaysFive best={best} waiting={drafts.length - heldBack} heldBack={heldBack} approved={approved.length} cap={card?.daily_cap ?? 5}
                onShowAll={() => setShowAll(true)} onChanged={() => { setActionError(null); refresh(); }}
                onDone={(m) => { setActionError(null); setToast(m); refresh(); }} onError={setActionError} />
            ) : (
              <>
                {best.length > 0 && (
                  <button className="btn btn-secondary btn-sm mb-4" onClick={() => { setShowAll(false); setNiche(null); }}>
                    Back to today's {best.length}
                  </button>
                )}
                {heldBack > 0 && (
                  <p className="mb-4 text-sm text-ink-2">
                    {heldBack} more {heldBack === 1 ? 'is' : 'are'} held back, because the address is only on the map. Look for "Held back" below.
                  </p>
                )}
                <Batches batches={batches} selected={niche} onSelect={setNiche}
                  onDone={(m) => { setActionError(null); setToast(m); refresh(); }} onError={setActionError} />
                {shownDrafts.length === 0 ? (
                  <p className="text-sm text-ink-2">No drafts waiting.</p>
                ) : (
                  <ul className="space-y-4">
                    {shownDrafts.map((d) => (
                      <DraftRow key={`${d.id}-${d.email}-${d.subject}-${d.body}`} item={d} onChanged={() => { setActionError(null); refresh(); }} onError={setActionError} />
                    ))}
                  </ul>
                )}
              </>
            )}
          </Card>

          <Card
            title={`Approved, ready to send (${approved.length})`}
            action={
              <button className="btn btn-primary btn-sm" onClick={() => send.run()} disabled={send.pending || approved.length === 0}>
                <Send className="size-4" aria-hidden="true" /> Send next
              </button>
            }
          >
            {(send.error ?? takeBack.error) && <Notice>{send.error ?? takeBack.error}</Notice>}
            <ul className="space-y-2 text-sm">
              {approved.map((a) => (
                <li key={a.id} className="flex items-start justify-between gap-3">
                  <div className="min-w-0 [overflow-wrap:anywhere]">
                    <span className="font-medium">{a.email}</span> <span className="text-ink-2">{a.subject}</span>
                    {a.last_error && <p className="text-xs text-flag">Last attempt failed: {a.last_error}</p>}
                  </div>
                  <button className="btn btn-ghost btn-sm shrink-0" disabled={takeBack.pending} onClick={() => takeBack.run(a.id)}>
                    <Undo2 className="size-4" aria-hidden="true" /> Take back <span className="sr-only">the mail to {a.email}</span>
                  </button>
                </li>
              ))}
              {approved.length === 0 && <li className="text-ink-2">Nothing approved yet.</li>}
            </ul>
            <p className="mt-3 text-xs text-ink-3">Sends one mail at a time, only on weekdays in business hours, within today's cap.</p>
          </Card>

          <Card
            title="Sent and replies"
            action={
              <button className="btn btn-secondary btn-sm" onClick={() => replies.run()} disabled={replies.pending}>
                <RefreshCw className={cn('size-4', replies.pending && 'animate-spin')} aria-hidden="true" /> Check replies
              </button>
            }
          >
            {replies.error && <Notice>{replies.error}</Notice>}
            <ul className="divide-y divide-rule text-sm">
              {history.map((h) => (
                <li key={h.id} className="flex items-center justify-between gap-3 py-2">
                  <span>{h.email} <span className="text-ink-3">{h.subject}</span></span>
                  <span className={cn('badge', STATUS_BADGE[h.status])}>{h.status}</span>
                </li>
              ))}
              {history.length === 0 && <li className="py-2 text-ink-2">No mail sent yet.</li>}
            </ul>
          </Card>

          {card?.by_source && card.by_source.length > 0 && <Sources rows={card.by_source} />}
        </div>
      </div>
      {toast && <Toast message={toast} onDone={() => setToast(null)} />}
    </>
  );
}
