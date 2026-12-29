import { useState } from 'react';
import { CopyButton, Field, Notice } from '../../components/ui';
import { api } from '../../services/api';
import type { InstagramChat, InstagramDesk } from '../../types';
import type { DeskChange } from './Instagram';

const WHO = { in: '', out: 'You', auto: 'Automatic reply' } as const;

function clock(iso: string) {
  return new Date(iso).toLocaleString('en-IN', { weekday: 'short', hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Kolkata' });
}

/** Messages people sent, the ones waiting for an answer first, and the automatic first reply. */
export function InstagramChats({ desk, onChange }: { desk: InstagramDesk; onChange: DeskChange }) {
  const waiting = desk.chats.filter((c) => c.waiting);
  const rest = desk.chats.filter((c) => !c.waiting);
  return (
    <section aria-labelledby="ig-chats">
      <h2 id="ig-chats" className="text-lg font-semibold">Messages {waiting.length > 0 && `(${waiting.length} waiting)`}</h2>
      {waiting.length === 0 && <p className="mt-1 text-sm text-ink-2">Nobody is waiting for an answer.</p>}
      {waiting.length > 0 && (
        <ul className="mt-3 space-y-4">
          {waiting.map((chat) => <Waiting key={`${chat.id}-${chat.last_in_at}`} chat={chat} onChange={onChange} />)}
        </ul>
      )}
      {rest.length > 0 && (
        <details className="mt-4 text-sm">
          <summary className="cursor-pointer font-medium">Answered ({rest.length})</summary>
          <ul className="mt-2 divide-y divide-rule border-y border-rule">
            {rest.map((c) => (
              <li key={c.id} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-2.5">
                <span className="min-w-0 [overflow-wrap:anywhere]"><span className="font-medium">@{c.handle}</span>{' '}
                  <span className="text-ink-2">{c.messages[c.messages.length - 1]?.text.slice(0, 90)}</span></span>
                <a href={c.url} target="_blank" rel="noopener noreferrer">Open the chat<span className="sr-only"> with {c.handle}</span></a>
              </li>
            ))}
          </ul>
        </details>
      )}
      <AutoReply key={`${desk.auto.on}-${desk.auto.text}`} auto={desk.auto} onChange={onChange} />
    </section>
  );
}

function Waiting({ chat, onChange }: { chat: InstagramChat; onChange: DeskChange }) {
  const [text, setText] = useState(chat.draft);
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const words = touched ? text : chat.draft;   // a draft that arrives later still shows, unless something was typed
  const run = async (call: Promise<InstagramDesk>, message: string) => {
    setBusy(true);
    const refused = await onChange(call, message);
    setBusy(false);
    setError(refused);
  };
  return (
    <li className="pane rounded-lg p-4">
      <h3 className="font-semibold [overflow-wrap:anywhere]">@{chat.handle}</h3>
      {chat.finding && <p className="text-sm text-ink-2">One of your twenty shops: {chat.finding}</p>}
      <ul className="mt-3 max-h-72 space-y-2 overflow-y-auto text-sm" tabIndex={0} aria-label={`Messages with ${chat.handle}`}>
        {chat.messages.map((m) => (
          <li key={m.id} className={m.direction === 'in' ? 'mr-8' : 'ml-8 text-right text-ink-2'}>
            <p className="whitespace-pre-line [overflow-wrap:anywhere]">{m.text}</p>
            <p className="text-xs text-ink-2">{[WHO[m.direction], clock(m.at)].filter(Boolean).join(', ')}</p>
          </li>
        ))}
      </ul>
      <Field className="mt-3" label={`Your answer to ${chat.handle}`} hint={chat.draft && !touched ? 'A draft. Change anything you like.' : undefined}>{(id) => (
        <textarea id={id} className="input min-h-24" value={words} maxLength={1000}
          onChange={(e) => { setTouched(true); setText(e.target.value); }} />
      )}</Field>
      {error && <div className="mt-2"><Notice>{error}</Notice></div>}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {chat.until ? (
          <button className="btn btn-primary btn-sm" disabled={busy || !words.trim()}
            onClick={() => run(api.instagramAnswer(chat.id, words), `Sent to @${chat.handle}.`)}>{busy ? 'Sending…' : 'Send'}</button>
        ) : <CopyButton text={words} label="Copy the answer" />}
        <a className="btn btn-secondary btn-sm" href={chat.url} target="_blank" rel="noopener noreferrer">Open the chat</a>
        <button className="btn btn-ghost btn-sm" disabled={busy} onClick={() => run(api.instagramCloseChat(chat.id), 'Moved to answered.')}>No answer needed</button>
        <span className="text-xs text-ink-2">
          {chat.until ? `Tiga can send it until ${clock(chat.until)}.` : 'A day has passed, so Instagram only takes an answer from the app.'}
        </span>
      </div>
    </li>
  );
}

function AutoReply({ auto, onChange }: { auto: InstagramDesk['auto']; onChange: DeskChange }) {
  const [text, setText] = useState(auto.text);
  const [error, setError] = useState<string | null>(null);
  const save = async (on: boolean, message: string) => setError(await onChange(api.instagramAuto(on, text), message));
  return (
    <div className="mt-6 max-w-[65ch]">
      <h3 className="font-semibold">Automatic first reply <span className={`badge ${auto.on ? 'badge-green' : 'badge-gray'}`}>{auto.on ? 'On' : 'Off'}</span></h3>
      <p className="mt-1 text-sm text-ink-2">
        Goes once to someone who writes to you first, while Tiga is running. Shops you wrote to never get it.
      </p>
      <Field className="mt-3" label="What it says">{(id) => (
        <textarea id={id} className="input min-h-24" value={text} maxLength={1000} onChange={(e) => setText(e.target.value)} />
      )}</Field>
      {error && <div className="mt-2"><Notice>{error}</Notice></div>}
      <div className="mt-3 flex flex-wrap gap-2">
        {auto.on ? (
          <>
            <button className="btn btn-secondary btn-sm" disabled={text.trim() === auto.text} onClick={() => save(true, 'New words saved.')}>Save the words</button>
            <button className="btn btn-ghost btn-sm" onClick={() => save(false, 'The automatic reply is off.')}>Switch off</button>
          </>
        ) : (
          <button className="btn btn-secondary btn-sm" disabled={!text.trim()} onClick={() => save(true, 'The automatic reply is on.')}>Approve these words and switch on</button>
        )}
      </div>
    </div>
  );
}
