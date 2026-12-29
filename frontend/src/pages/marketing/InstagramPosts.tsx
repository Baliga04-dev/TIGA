import { useState } from 'react';
import { Download } from 'lucide-react';
import { CopyButton, Field, Modal, Notice } from '../../components/ui';
import { api } from '../../services/api';
import type { InstagramCard, InstagramDesk, InstagramPost } from '../../types';
import type { DeskChange } from './Instagram';
import { shortDate } from './shared';

const picture = (post: InstagramPost, n = 1) => `/api/instagram/posts/${post.id}/picture/${n}?v=${post.version}`;

function slot(iso: string) {
  return new Date(iso).toLocaleString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Kolkata' });
}

/** Every post with the picture and the words exactly as they would go up. Nothing is posted without a yes here. */
export function InstagramPosts({ desk, onChange }: { desk: InstagramDesk; onChange: DeskChange }) {
  const [editing, setEditing] = useState<InstagramPost | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const of = (...s: InstagramPost['status'][]) => desk.posts.filter((p) => s.includes(p.status));
  const drafts = of('draft');
  const going = of('failed', 'publishing', 'approved');
  const over = of('posted', 'skipped');

  const run = async (call: Promise<InstagramDesk>, message: string) => {
    setBusy(true);
    setError(await onChange(call, message));
    setBusy(false);
  };
  const approve = (posts: InstagramPost[]) => run(
    api.instagramApprove(posts.map(({ id, version }) => ({ id, version }))),
    posts.length === 1 ? `“${posts[0].title}” is approved.` : `${posts.length} posts approved.`);
  const move = (post: InstagramPost, step: 'back' | 'skip' | 'posted', message: string) => run(api.instagramMovePost(post.id, step), message);
  const actions = { busy, connected: !!desk.account && !desk.account.broken, approve, move, edit: setEditing };

  return (
    <section aria-labelledby="ig-posts">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="max-w-[65ch]">
          <h2 id="ig-posts" className="text-lg font-semibold">Posts</h2>
          <p className="mt-1 text-sm text-ink-2">
            The first three go out an hour apart, then one every Monday, Wednesday and Friday evening. Instagram collects pictures from a
            public address, so approving a post also puts its picture on a separate branch of your website's GitHub repository. The website itself doesn't change.
          </p>
        </div>
        {drafts.length > 1 && (
          <button className="btn btn-primary" disabled={busy} onClick={() => approve(drafts)}>Approve all {drafts.length}</button>
        )}
      </div>
      {desk.missing && <div className="mt-3"><Notice tone="info" title="Pictures can't go out yet">{desk.missing}</Notice></div>}
      {error && <div className="mt-3"><Notice>{error}</Notice></div>}
      {drafts.length > 0 && <Shelf title={`To read (${drafts.length})`} posts={drafts} {...actions} />}
      {going.length > 0 && <Shelf title={`Going out (${going.length})`} posts={going} {...actions} />}
      {desk.posts.length === 0 && <p className="mt-3 text-sm text-ink-2">No posts are written yet.</p>}
      {over.length > 0 && (
        <details className="mt-6 text-sm">
          <summary className="cursor-pointer font-medium">Posted and left out ({over.length})</summary>
          <ul className="mt-2 divide-y divide-rule border-y border-rule">
            {over.map((p) => (
              <li key={p.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-2.5">
                <span><span className="font-medium">{p.title}</span>{' '}
                  <span className="text-ink-2">{p.status === 'posted' ? `Posted ${shortDate(p.posted_at)}` : 'Left out'}</span></span>
                {p.link && <a href={p.link} target="_blank" rel="noopener noreferrer">See it on Instagram</a>}
                {p.status === 'skipped' && <button className="btn btn-ghost btn-sm" disabled={busy} onClick={() => move(p, 'back', `“${p.title}” is back.`)}>Bring back</button>}
              </li>
            ))}
          </ul>
        </details>
      )}
      {editing && <EditPost post={editing} onClose={() => setEditing(null)} onChange={onChange} />}
    </section>
  );
}

interface Actions {
  busy: boolean;
  connected: boolean;
  approve: (posts: InstagramPost[]) => void;
  move: (post: InstagramPost, step: 'back' | 'skip' | 'posted', message: string) => void;
  edit: (post: InstagramPost) => void;
}

function Shelf({ title, posts, ...actions }: { title: string; posts: InstagramPost[] } & Actions) {
  return (
    <>
      <h3 className="mt-6 font-semibold">{title}</h3>
      <ul className="mt-3 grid gap-x-6 gap-y-8 sm:grid-cols-2 xl:grid-cols-3">
        {posts.map((p) => <Post key={p.id} post={p} {...actions} />)}
      </ul>
    </>
  );
}

function when(post: InstagramPost, connected: boolean) {
  if (post.status === 'publishing') return 'Instagram hasn\'t confirmed it yet. Tiga looks at your profile before trying again.';
  if (post.status === 'failed') return `Didn't go up: ${post.error}`;
  if (post.status !== 'approved') return '';
  return `${connected ? `Goes out ${slot(post.goes_out)}` : 'Approved. It goes out once Instagram is connected.'}${post.error ? ` Last try: ${post.error}` : ''}`;
}

function Post({ post, busy, connected, approve, move, edit }: { post: InstagramPost } & Actions) {
  const state = when(post, connected);
  const name = <> <span className="sr-only">“{post.title}”</span></>;
  return (
    <li className="flex min-w-0 flex-col">
      <div className="flex snap-x gap-2 overflow-x-auto">
        {post.cards.map((card, i) => (
          <img key={i} src={picture(post, i + 1)} alt={[card.head, ...(card.rows ?? []), card.body].filter(Boolean).join('. ')}
            width={1080} height={1350} loading="lazy" className="h-auto w-full shrink-0 snap-start rounded-lg" />
        ))}
      </div>
      <h4 className="mt-3 font-semibold">{post.title}</h4>
      {state && <p className={`text-sm ${post.status === 'failed' ? 'text-flag' : 'text-ink-2'}`}>{state}</p>}
      <p className="mt-2 whitespace-pre-line text-sm leading-relaxed [overflow-wrap:anywhere]">{post.caption}</p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {(post.status === 'draft' || post.status === 'failed') && (
          <button className="btn btn-secondary btn-sm" disabled={busy} onClick={() => approve([post])}>{post.status === 'failed' ? 'Try again' : 'Approve'}{name}</button>
        )}
        {post.status === 'draft' && <button className="btn btn-ghost btn-sm" disabled={busy} onClick={() => edit(post)}>Edit{name}</button>}
        {post.status === 'draft' && <button className="btn btn-ghost btn-sm" disabled={busy} onClick={() => move(post, 'skip', `“${post.title}” is left out.`)}>Leave out{name}</button>}
        {(post.status === 'approved' || post.status === 'failed') && (
          <button className="btn btn-ghost btn-sm" disabled={busy} onClick={() => move(post, 'back', `“${post.title}” won't go out.`)}>Take back{name}</button>
        )}
      </div>
      {!connected && (post.status === 'draft' || post.status === 'approved') && (
        <details className="mt-2 text-sm">
          <summary className="cursor-pointer text-ink-2">Post it by hand{name}</summary>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            {post.cards.map((_, i) => (
              <a key={i} className="btn btn-ghost btn-sm" href={picture(post, i + 1)} download={`${post.title}${post.cards.length > 1 ? ` ${i + 1}` : ''}.jpg`}>
                <Download className="size-4" aria-hidden="true" /> Picture{post.cards.length > 1 && ` ${i + 1}`}
              </a>
            ))}
            <CopyButton text={post.caption} label="Copy the text" />
            <button className="btn btn-ghost btn-sm" disabled={busy} onClick={() => move(post, 'posted', `“${post.title}” is marked as posted.`)}>I posted it{name}</button>
          </div>
        </details>
      )}
    </li>
  );
}

const FIELDS: Record<InstagramCard['kind'], ('body' | 'rows' | 'address' | 'says')[]> = {
  sign: ['body'], list: ['rows'], browser: ['address', 'says', 'body'], phone: ['body'],
};
const LABEL = { body: 'Smaller words', rows: 'Lines, one on each row', address: 'Address in the browser', says: 'What the browser shows' } as const;

function EditPost({ post, onClose, onChange }: { post: InstagramPost; onClose: () => void; onChange: DeskChange }) {
  const [cards, setCards] = useState(post.cards);
  const [caption, setCaption] = useState(post.caption);
  const [error, setError] = useState<string | null>(null);
  const set = (i: number, part: Partial<InstagramCard>) => setCards((all) => all.map((c, j) => (j === i ? { ...c, ...part } : c)));
  const save = async () => {
    const tidy = cards.map((c) => (c.rows ? { ...c, rows: c.rows.map((r) => r.trim()).filter(Boolean) } : c));
    const refused = await onChange(api.instagramEditPost(post.id, tidy, caption), 'Saved. The picture is drawn again.');
    if (refused) setError(refused);
    else onClose();
  };
  return (
    <Modal title={`Edit “${post.title}”`} onClose={onClose}>
      {cards.map((card, i) => (
        <fieldset key={i} className="mb-5 space-y-3">
          <legend className="font-semibold">{cards.length > 1 ? `Picture ${i + 1}` : 'On the picture'}</legend>
          <Field label="Big words">{(id) => <input id={id} className="input" maxLength={90} value={card.head} onChange={(e) => set(i, { head: e.target.value })} />}</Field>
          {FIELDS[card.kind].map((f) => (
            <Field key={f} label={LABEL[f]}>{(id) => (f === 'address' || f === 'says'
              ? <input id={id} className="input" maxLength={60} value={card[f] ?? ''} onChange={(e) => set(i, { [f]: e.target.value })} />
              : <textarea id={id} className="input min-h-20" value={f === 'rows' ? (card.rows ?? []).join('\n') : card.body ?? ''}
                  onChange={(e) => set(i, f === 'rows' ? { rows: e.target.value.split('\n') } : { body: e.target.value })} />)}</Field>
          ))}
        </fieldset>
      ))}
      <Field label="Text under the post">{(id) => <textarea id={id} className="input min-h-48" maxLength={2200} value={caption} onChange={(e) => setCaption(e.target.value)} />}</Field>
      {error && <div className="mt-3"><Notice>{error}</Notice></div>}
      <div className="mt-4 flex gap-2">
        <button className="btn btn-primary" onClick={save} disabled={!caption.trim()}>Save</button>
        <button className="btn btn-ghost" onClick={onClose}>Cancel</button>
      </div>
    </Modal>
  );
}
