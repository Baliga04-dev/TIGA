import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { Printer } from 'lucide-react';
import { CopyButton, Field, Notice } from '../../components/ui';
import { api } from '../../services/api';
import type { Offer } from '../../types';
import { errorText } from './shared';

/** What to offer a shop besides a website, in words to say. Amounts stay on the rate card, never here. */
export function OffersPanel({ onToast }: { onToast: (m: string) => void }) {
  const [offers, setOffers] = useState<Offer[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listOffers().then((r) => setOffers(r.items)).catch((e) => setError(errorText(e)));
  }, []);

  if (error) return <Notice title="Couldn't load the offers">{error}</Notice>;
  if (!offers) return <p className="text-sm text-ink-2">Loading the offers…</p>;
  return (
    <div>
      <p className="mb-6 max-w-[65ch] text-sm text-ink-2">
        No amounts here or on your website. Your prices stay in <Link to="/settings">Settings</Link>, and only go into a
        proposal you send. Say these in person, or to people who already know you.
      </p>
      <div className="divide-y divide-rule border-y border-rule">
        {offers.map((o) => <OfferRow key={o.id} offer={o} onOffers={setOffers} onToast={onToast} />)}
      </div>
    </div>
  );
}

function OfferRow({ offer, onOffers, onToast }: { offer: Offer; onOffers: (o: Offer[]) => void; onToast: (m: string) => void }) {
  return (
    <section aria-labelledby={`offer-${offer.id}`} className="grid gap-x-10 gap-y-5 py-7 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
      <div>
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <h2 id={`offer-${offer.id}`} className="text-lg font-semibold">{offer.title}</h2>
          {!offer.priced && <Link to="/settings" className="text-sm">Set your price</Link>}
        </div>
        <p className="mt-1 max-w-[55ch] text-sm text-ink-2">{offer.who}</p>
        <h3 className="label mt-4">What they get</h3>
        <ul className="list-disc space-y-1 pl-5 text-sm">{offer.get.map((g) => <li key={g}>{g}</li>)}</ul>
        {offer.ask.length > 0 && (
          <>
            <h3 className="label mt-4">What you ask for</h3>
            <ul className="list-disc space-y-1 pl-5 text-sm">{offer.ask.map((a) => <li key={a}>{a}</li>)}</ul>
          </>
        )}
      </div>
      <div className="space-y-4">
        {offer.say && (
          <div className="pane rounded-lg p-4">
            <div className="flex items-center justify-between gap-3">
              <h3 className="font-semibold">What to say</h3>
              <CopyButton text={offer.say} />
            </div>
            <p className="mt-2 text-sm leading-relaxed [overflow-wrap:anywhere]">{offer.say}</p>
          </div>
        )}
        {offer.places !== undefined && <FoundingPlaces offer={offer} onOffers={onOffers} onToast={onToast} />}
        {offer.steps && (
          <details className="text-sm">
            <summary className="cursor-pointer font-medium">The setup, step by step ({offer.steps.length})</summary>
            <ol className="mt-3 list-decimal space-y-2 pl-5">
              {offer.steps.map((s) => <li key={s.title}><span className="font-medium">{s.title}.</span> <span className="text-ink-2">{s.how}</span></li>)}
            </ol>
          </details>
        )}
        {offer.note && <p className="max-w-[60ch] text-sm text-ink-2">{offer.note}</p>}
        {offer.print && (
          <a className="btn btn-secondary btn-sm" href={`/api/marketing/print/${offer.print}`} target="_blank" rel="noopener noreferrer">
            <Printer className="size-4" aria-hidden="true" /> {offer.id === 'founding' ? 'Print a blank founding note' : 'Print the checklist'}
          </a>
        )}
      </div>
    </section>
  );
}

function FoundingPlaces({ offer, onOffers, onToast }: { offer: Offer; onOffers: (o: Offer[]) => void; onToast: (m: string) => void }) {
  const [shop, setShop] = useState('');
  const [error, setError] = useState<string | null>(null);
  const taken = offer.taken ?? [];
  const left = (offer.places ?? 0) - taken.length;

  const change = async (call: Promise<{ items: Offer[] }>, message: string) => {
    try {
      onOffers((await call).items);
      setError(null);
      setShop('');
      onToast(message);
    } catch (err) {
      setError(errorText(err));
    }
  };
  const add = (e: FormEvent) => { e.preventDefault(); void change(api.addFoundingShop(shop), `${shop.trim()} has a founding place.`); };

  return (
    <div>
      <h3 className="font-semibold">{left === 0 ? 'All founding places are taken' : `${left} of ${offer.places} places left`}</h3>
      {left === 0 && <p className="mt-1 text-sm text-ink-2">Stop offering this now, so "three founding shops" stays true.</p>}
      {taken.length > 0 && (
        <ul className="mt-2 divide-y divide-rule border-y border-rule text-sm">
          {taken.map((t) => (
            <li key={t.shop} className="flex flex-wrap items-center justify-between gap-2 py-2">
              <span className="min-w-0 font-medium [overflow-wrap:anywhere]">{t.shop}</span>
              <span className="flex gap-2">
                <a className="btn btn-ghost btn-sm" href={`/api/marketing/print/founding?${new URLSearchParams({ shop: t.shop })}`} target="_blank" rel="noopener noreferrer">
                  Print the note <span className="sr-only">for {t.shop}</span>
                </a>
                <button className="btn btn-ghost btn-sm" onClick={() => change(api.removeFoundingShop(t.shop), `${t.shop} removed.`)}>
                  Remove <span className="sr-only">{t.shop}</span>
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}
      {left > 0 && (
        <form onSubmit={add} className="mt-3 flex flex-wrap items-end gap-2">
          <Field label="A shop that said yes" className="min-w-0 flex-1 basis-48">{(id) => (
            <input id={id} className="input" value={shop} onChange={(e) => setShop(e.target.value)} maxLength={120} autoComplete="off" />
          )}</Field>
          <button className="btn btn-secondary" disabled={!shop.trim()}>Give a place</button>
        </form>
      )}
      {error && <p role="alert" className="mt-2 text-sm text-flag">{error}</p>}
    </div>
  );
}
