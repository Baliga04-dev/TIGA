import { useEffect, useState } from 'react';
import { ExternalLink } from 'lucide-react';
import { Field, Notice } from '../../components/ui';
import { api } from '../../services/api';
import type { InstagramOutcome, InstagramShop, InstagramSummary } from '../../types';
import { CATEGORIES, errorText, shortDate } from './shared';

const KIND = new Map<string, string>(CATEGORIES);
const STATUS: Record<InstagramOutcome, string> = {
  ready: 'To send', sent: 'Sent', replied: 'Replied', interested: 'Interested', declined: 'Said no', skipped: 'Left out',
};
type Test = { items: InstagramShop[]; summary: InstagramSummary };
type Change = (call: Promise<Test>, message: string) => Promise<boolean>;

/** Twenty shops, one message each. Instagram lets no program write first, so the owner sends them: one press copies the
 *  words and opens the chat, a second says it went. */
export function InstagramShops({ onToast }: { onToast: (m: string) => void }) {
  const [test, setTest] = useState<Test | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.instagramTest().then(setTest).catch((e) => setError(errorText(e)));
  }, []);

  if (error && !test) return <Notice title="Couldn't load the Instagram test">{error}</Notice>;
  if (!test) return <p className="text-sm text-ink-2">Loading the shops…</p>;
  if (test.items.length === 0) return <p className="text-sm text-ink-2">No shops are in the test yet.</p>;

  const { items, summary: s } = test;
  const toSend = items.filter((i) => i.status === 'ready');
  const left = Math.max(s.a_day - s.sent_today, 0);
  const today = toSend.slice(0, left);
  const later = toSend.slice(left);
  const done = items.filter((i) => i.status !== 'ready');
  const change: Change = async (call, message) => {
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
    <section aria-labelledby="ig-send">
      <h2 id="ig-send" className="text-lg font-semibold">First messages</h2>
      <p className="mb-4 mt-1 max-w-[65ch] text-sm text-ink-2">
        A test of Instagram against email: one message to each of {s.size} shops, {s.a_day} a day, no reminder. Instagram doesn't let any
        program write first, so you send these yourself. The same list is on Tiga's phone page. Put your first three posts up before you start,
        because shops will look at your profile.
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

      {today.length > 0 && (
        <>
          <h3 className="font-semibold">Today ({today.length})</h3>
          <ul className="mt-2 divide-y divide-rule border-y border-rule">
            {today.map((shop) => <ShopRow key={shop.id} shop={shop} onChange={change} />)}
          </ul>
        </>
      )}
      {today.length === 0 && later.length > 0 && <p className="text-sm">That's today's {s.a_day} done. The next ones are for tomorrow.</p>}
      {later.length > 0 && (
        <details className="mt-6">
          <summary className="cursor-pointer text-sm font-medium">Later ({later.length})</summary>
          <ul className="mt-2 divide-y divide-rule border-y border-rule">
            {later.map((shop) => <ShopRow key={shop.id} shop={shop} onChange={change} />)}
          </ul>
        </details>
      )}
      {done.length > 0 && (
        <>
          <h3 className="mt-8 font-semibold">Done ({done.length})</h3>
          <ul className="mt-2 divide-y divide-rule border-y border-rule">
            {done.map((shop) => <DoneRow key={shop.id} shop={shop} onChange={change} />)}
          </ul>
        </>
      )}
    </section>
  );
}

function ShopRow({ shop, onChange }: { shop: InstagramShop; onChange: Change }) {
  const [text, setText] = useState<string | null>(null);   // null while it is only being read
  const [copied, setCopied] = useState<'no' | 'yes' | 'failed'>('no');
  const mark = (outcome: InstagramOutcome, message: string) => onChange(api.instagramOutcome(shop.id, outcome), message);
  const copy = () => { navigator.clipboard.writeText(shop.message).then(() => setCopied('yes'), () => setCopied('failed')); };
  return (
    <li className="grid gap-x-10 gap-y-3 py-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
      <div className="min-w-0 text-sm">
        <h4 className="text-base font-semibold [overflow-wrap:anywhere]">{shop.name}</h4>
        <p className="text-ink-2 [overflow-wrap:anywhere]">{[KIND.get(shop.category), shop.area].filter(Boolean).join(', ')}</p>
        <p className="mt-3 [overflow-wrap:anywhere]">{shop.finding}</p>
        {shop.warning && <p className="mt-2 font-medium text-flag">{shop.warning}</p>}
        <p className="mt-1 flex flex-wrap gap-x-4">
          {shop.page && <a href={shop.page} target="_blank" rel="noopener noreferrer">See it yourself</a>}
          <a href={shop.profile_url} target="_blank" rel="noopener noreferrer">@{shop.handle}</a>
        </p>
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
              <a className={`btn btn-sm ${copied === 'yes' ? 'btn-secondary' : 'btn-primary'}`} href={shop.chat_url} target="_blank" rel="noopener noreferrer" onClick={copy}>
                <ExternalLink className="size-4" aria-hidden="true" /> Copy and open the chat <span className="sr-only">with {shop.name}</span>
              </a>
              <button className={`btn btn-sm ${copied === 'yes' ? 'btn-primary' : 'btn-secondary'}`} onClick={() => mark('sent', `Marked as sent to ${shop.name}.`)}>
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
        <p role="status" className="mt-2 text-xs text-ink-2">
          {copied === 'yes' ? 'Copied. Paste it in the chat, send it, then press “I sent it”.' : copied === 'failed' ? 'The browser didn\'t let Tiga copy it. Select the message and copy it yourself.' : ''}
        </p>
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
