import { useEffect, useState } from 'react';
import { api } from '../../services/api';
import type { LearnLink, LearnTrack } from '../../types';
import { Notice } from '../../components/ui';

function Out({ link }: { link: LearnLink }) {
  return <a className="text-pen underline underline-offset-2" href={link.url} target="_blank" rel="noreferrer">{link.label}</a>;
}

function Track({ track: t }: { track: LearnTrack }) {
  return (
    <li className="py-5">
      <p className="text-xs font-medium text-ink-3">{t.week ? `Week ${t.week} · ` : ''}Track {t.number}</p>
      <h3 className="text-base font-semibold">{t.title}</h3>
      <p className="mt-2 text-sm text-ink">{t.build}</p>
      <p className="mt-1 text-sm text-ink-2">{t.shows}</p>
      <dl className="mt-3 grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[8rem_1fr]">
        {t.guide && <><dt className="text-ink-3">Guide</dt><dd><Out link={t.guide} /></dd></>}
        {t.section && <><dt className="text-ink-3">Build your own X</dt><dd><Out link={t.section} /></dd></>}
        {t.lists.length > 0 && (
          <><dt className="text-ink-3">Awesome lists</dt>
            <dd className="flex flex-wrap gap-x-3">{t.lists.map((l) => <Out key={l.url} link={l} />)}</dd></>
        )}
        {t.covers && <><dt className="text-ink-3">You learn</dt><dd className="text-ink-2">{t.covers.replace(/`/g, '')}</dd></>}
        {t.code && <><dt className="text-ink-3">In Tiga</dt><dd className="break-words font-mono text-xs leading-5 text-ink-2">{t.code}</dd></>}
        {t.lesson && (
          <><dt className="text-ink-3">Lesson</dt>
            <dd><a className="text-pen underline underline-offset-2" href={`/api/learn/lessons/${t.lesson}`} target="_blank" rel="noreferrer">Read the lesson</a></dd></>
        )}
      </dl>
    </li>
  );
}

/** The 12 tracks from learn_workspace/RESOURCES.md, the ones with a week first (docs/adr/0008). */
export function Tracks({ onHidden }: { onHidden: () => void }) {
  const [items, setItems] = useState<LearnTrack[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.learnTracks()
      .then((r) => setItems(r.items))
      .catch((e: Error & { status?: number }) => { if (e.status === 404) onHidden(); else setError(e.message); });
  }, [onHidden]);

  if (error) return <Notice>{error}</Notice>;
  if (!items) return <div className="skeleton h-64 w-full" aria-busy="true" aria-label="Loading the tracks" />;
  if (items.length === 0) return <Notice tone="info">No tracks found in learn_workspace/RESOURCES.md.</Notice>;

  const groups = [
    { id: 'month', title: 'Your first month', tracks: items.filter((t) => t.week).sort((a, b) => a.week! - b.week!) },
    { id: 'rest', title: 'The other tracks', tracks: items.filter((t) => !t.week) },
  ].filter((g) => g.tracks.length > 0);
  return (
    <div className="max-w-3xl space-y-10">
      {groups.map((g) => (
        <section key={g.id} aria-labelledby={`tracks-${g.id}`}>
          <h2 id={`tracks-${g.id}`} className="text-lg font-semibold">{g.title}</h2>
          <ol className="divide-y divide-rule">{g.tracks.map((t) => <Track key={t.number} track={t} />)}</ol>
        </section>
      ))}
    </div>
  );
}
