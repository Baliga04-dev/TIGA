import { useEffect, useState } from 'react';
import { ExternalLink } from 'lucide-react';
import { CopyButton, Field, Notice } from '../../components/ui';
import { api } from '../../services/api';
import type { InstagramOutcome, InstagramShop, InstagramSummary } from '../../types';
import { CATEGORIES, errorText, shortDate } from './shared';

const KIND = new Map<string, string>(CATEGORIES);
const STATUS: Record<InstagramOutcome, string> = {
  ready: 'To send', sent: 'Sent', replied: 'Replied', interested: 'Interested', declined: 'Said no', skipped: 'Left out',
};

/** Twenty shops, one message each. Tiga keeps the words; the owner sends them from their own Instagram and says how it went. */
export function InstagramPanel({ onToast }: { onToast: (m: string) => void }) {
  const [test, setTest] = useState<{ items: InstagramShop[]; summary: InstagramSummary } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.instagramTest().then(setTest).catch((e) => setError(errorText(e)));
  }, []);

  if (error && !test) return <Notice title="Couldn't load the Instagram test">{error}</Notice>;
  if (!test) return <p className="text-sm text-ink-2">Loading the shops…</p>;
  if (test.items.length === 0) return <p className="text-sm text-ink-2">No shops are in the test yet.</p>;

  const { items, summary: s } = test;
  const toSend = items.filter((i) => i.status === 'ready');
  const done = items.filter((i) => i.status !== 'ready');
  const change = async (call: Promise<{ items: InstagramShop[]; summary: InstagramSummary }>, message: string) => {
    try {
      setTest(await call);
      setError(null);
      onToast(message);
      return true;
    } catch (e) {
      setError(errorText(e));
      return false;
    }
  };

  return (
    <div>
      <p className="mb-4 max-w-[65ch] text-sm text-ink-2">
        A test of Instagram against email. Open a shop's profile, check it's still active, paste the message and send it from
        your own account. Send about {s.a_day} a day, one message to each shop and no reminder.
      </p>
      <dl aria-label="The test so far" className="pane strip mb-6 grid grid-cols-2 overflow-hidden rounded-lg sm:grid-cols-4">
        {([['Sent', `${s.sent} / ${s.size}`], ['Sent today', s.sent_today], ['Answered', s.replies],
          ['Answered by mail', `${s.mail_replies} of ${s.mails}`]] as const).map(([label, value]) => (
          <div key={label} className="p-3"><dt className="text-xs text-ink-2">{label}</dt><dd className="figure text-2xl">{value}</dd></div>
        ))}
      </dl>
      {s.verdict ? <div className="mb-6"><Notice tone="info" title="Two weeks are over">{s.verdict}</Notice></div>
        : s.decide_on && <p className="mb-6 text-sm">All sent. Compare the two on {shortDate(s.decide_on)}.</p>}
      {error && <div className="mb-4"><Notice>{error}</Notice></div>}

      {toSend.length > 0 && (
        <section aria-labelledby="ig-send">
          <h2 id="ig-send" className="text-lg font-semibold">To send ({toSend.length})</h2>
          <ul className="mt-2 divide-y divide-rule border-y border-rule">
            {toSend.map((shop) => <ShopRow key={shop.id} shop={shop} onChange={change} />)}
          </ul>
        </section>
      )}
      {done.length > 0 && (
        <section aria-labelledby="ig-done" className="mt-8">
          <h2 id="ig-done" className="text-lg font-semibold">Done ({done.length})</h2>
          <ul className="mt-2 divide-y divide-rule border-y border-rule">
            {done.map((shop) => <DoneRow key={shop.id} shop={shop} onChange={change} />)}
          </ul>
        </section>
      )}
    </div>
  );
}

type Change = (call: Promise<{ items: InstagramShop[]; summary: InstagramSummary }>, message: string) => Promise<boolean>;

function ShopRow({ shop, onChange }: { shop: InstagramShop; onChange: Change }) {
  const [text, setText] = useState<string | null>(null);   // null while it is only being read
  const mark = (outcome: InstagramOutcome, message: string) => onChange(api.instagramOutcome(shop.id, outcome), message);
  return (
    <li className="grid gap-x-10 gap-y-3 py-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
      <div className="min-w-0 text-sm">
        <h3 className="text-base font-semibold [overflow-wrap:anywhere]">{shop.name}</h3>
        <p className="text-ink-2 [overflow-wrap:anywhere]">{[KIND.get(shop.category), shop.area].filter(Boolean).join(', ')}</p>
        <p className="mt-3 [overflow-wrap:anywhere]">{shop.finding}</p>
        {shop.page && <a className="mt-1 inline-block" href={shop.page} target="_blank" rel="noopener noreferrer">See it yourself</a>}
      </div>
      <div className="min-w-0">
        {text === null ? (
          <p className="whitespace-pre-line text-sm leading-relaxed [overflow-wrap:anywhere]">{shop.message}</p>
        ) : (
          <Field label={`Message to ${shop.name}`}>{(id) => (
            <textarea id={id} className="input min-h-40" value={text} maxLength={1000} onChange={(e) => setText(e.target.value)} />
          )}</Field>
        )}
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {text === null ? (
            <>
              <CopyButton text={shop.message} label="Copy the message" />
              <a className="btn btn-secondary btn-sm" href={shop.profile_url} target="_blank" rel="noopener noreferrer">
                <ExternalLink className="size-4" aria-hidden="true" /> Open @{shop.handle}
              </a>
              <button className="btn btn-success btn-sm" onClick={() => mark('sent', `Marked as sent to ${shop.name}.`)}>
                I sent it <span className="sr-only">to {shop.name}</span>
              </button>
              <button className="btn btn-ghost btn-sm" onClick={() => setText(shop.message)}>Edit <span className="sr-only">the message to {shop.name}</span></button>
              <button className="btn btn-ghost btn-sm" onClick={() => mark('skipped', `${shop.name} left out.`)}>
                Leave out <span className="sr-only">{shop.name}</span>
              </button>
            </>
          ) : (
            <>
              <button className="btn btn-primary btn-sm" disabled={!text.trim()}
                onClick={async () => { if (await onChange(api.instagramMessage(shop.id, text), 'Message saved.')) setText(null); }}>Save</button>
              <button className="btn btn-ghost btn-sm" onClick={() => setText(null)}>Cancel</button>
            </>
          )}
        </div>
      </div>
    </li>
  );
}

function DoneRow({ shop, onChange }: { shop: InstagramShop; onChange: Change }) {
  const mark = (outcome: InstagramOutcome, message: string) => onChange(api.instagramOutcome(shop.id, outcome), message);
  const next: [InstagramOutcome, string][] = shop.status === 'sent' ? [['replied', 'They replied'], ['interested', 'Interested'], ['declined', 'Said no']]
    : shop.status === 'replied' ? [['interested', 'Interested'], ['declined', 'Said no']] : [];
  return (
    <li className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-3 text-sm">
      <span className="min-w-0 [overflow-wrap:anywhere]">
        <span className="font-medium">{shop.name}</span>{' '}
        <span className="text-ink-2">{STATUS[shop.status]}{shop.sent_at && `, sent ${shortDate(shop.sent_at)}`}</span>
      </span>
      <span className="flex flex-wrap gap-2">
        {next.map(([outcome, label]) => (
          <button key={outcome} className="btn btn-secondary btn-sm" onClick={() => mark(outcome, `${shop.name}: ${STATUS[outcome].toLowerCase()}.`)}>
            {label} <span className="sr-only">({shop.name})</span>
          </button>
        ))}
        {(shop.status === 'sent' || shop.status === 'skipped') && (
          <button className="btn btn-ghost btn-sm" onClick={() => mark('ready', `${shop.name} is back on the list.`)}>
            Undo <span className="sr-only">for {shop.name}</span>
          </button>
        )}
      </span>
    </li>
  );
}
