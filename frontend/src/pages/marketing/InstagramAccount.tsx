import { useState, type FormEvent } from 'react';
import { Field, Notice } from '../../components/ui';
import { api } from '../../services/api';
import type { InstagramDesk } from '../../types';
import type { DeskChange } from './Instagram';
import { shortDate } from './shared';

/** Which account is connected, or how to connect one. The token goes to this PC's own Tiga and is never shown again. */
export function InstagramAccount({ desk, onChange }: { desk: InstagramDesk; onChange: DeskChange }) {
  const [token, setToken] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const who = desk.account;

  const run = async (call: ReturnType<typeof api.instagramDesk>, message: string) => {
    setBusy(true);
    const refused = await onChange(call, message);
    setBusy(false);
    setError(refused);
    return !refused;
  };
  const connect = async (e: FormEvent) => {
    e.preventDefault();
    if (await run(api.instagramConnect(token), 'Instagram is connected.')) setToken('');
  };

  return (
    <section aria-labelledby="ig-account">
      <h2 id="ig-account" className="text-lg font-semibold">
        {who ? `@${who.username}` : 'Connect your Instagram'}
      </h2>
      {who && !who.broken && (
        <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
          <p className="text-ink-2">
            Connected, {who.followers} {who.followers === 1 ? 'follower' : 'followers'}. Tiga renews the connection by itself (this one lasts until {shortDate(who.expires_at)}).
          </p>
          <span className="flex gap-2">
            <button className="btn btn-secondary btn-sm" disabled={busy} onClick={() => run(api.instagramCheck(), 'Checked Instagram just now.')}>
              {busy ? 'Checking…' : 'Check now'}
            </button>
            <button className="btn btn-ghost btn-sm" disabled={busy} onClick={() => run(api.instagramDisconnect(), 'Disconnected.')}>Disconnect</button>
          </span>
        </div>
      )}
      {who && !who.broken && !who.reads && (
        <div className="mt-3"><Notice tone="info" title="Tiga can post, but can't read messages yet">
          Instagram said: {who.reads_error} In the Instagram app, open Settings, then Messages and story replies, and allow access to messages. Then connect again.
        </Notice></div>
      )}
      {who?.broken && (
        <div className="mt-3"><Notice title="Instagram ended the connection">{who.broken} Make a new token and paste it below.</Notice></div>
      )}
      {(!who || who.broken) && (
        <div className="mt-2 grid gap-x-10 gap-y-5 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
          <ol className="list-decimal space-y-2 pl-5 text-sm">
            <li>In the Instagram app, make the account and switch it to a business account.</li>
            <li>
              On <a href="https://developers.facebook.com/apps/" target="_blank" rel="noopener noreferrer">Meta's developer page</a>, create
              an app for Instagram, open “API setup with Instagram login” and add your account.
            </li>
            <li>Press Generate token there, copy it, and paste it here.</li>
          </ol>
          <form onSubmit={connect}>
            <Field label="Token from Meta" hint="It stays on this PC. Tiga never asks for your Instagram password.">{(id) => (
              <input id={id} className="input" type="password" autoComplete="off" spellCheck={false} value={token} onChange={(e) => setToken(e.target.value)} />
            )}</Field>
            <button className="btn btn-secondary mt-3" disabled={busy || !token.trim()}>{busy ? 'Connecting…' : 'Connect'}</button>
          </form>
        </div>
      )}
      {error && <div className="mt-3"><Notice>{error}</Notice></div>}
    </section>
  );
}
