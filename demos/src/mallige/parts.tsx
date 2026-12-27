import credits from "../data/credits-salon.json";
import { Credits, makePic } from "../shared/ui";

// What the salon's pages share: its name, its flower, its photos and its footer.
export const SHOP = "Mallige";
export const CLOSED_DAY = 2; // Tuesday
export const Pic = makePic("salon", credits);

export type Group = { id: string; name: string };
export type Service = { id: string; group: string; name: string; minutes: number; note: string };

export function Flower({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden className={className}>
      {[0, 72, 144, 216, 288].map((r) => <ellipse key={r} cx="16" cy="8.5" rx="3.6" ry="6.5" fill="currentColor" transform={`rotate(${r} 16 16)`} />)}
      <circle cx="16" cy="16" r="2.6" fill="rgb(var(--accent))" />
    </svg>
  );
}

export function Footer() {
  return (
    <footer className="bg-ink text-ground">
      <div className="page grid gap-10 py-16 md:grid-cols-[1.4fr_1fr]">
        <div>
          <p className="flex items-center gap-3 font-display text-6xl italic md:text-8xl"><Flower className="h-12 w-12 text-ground md:h-16 md:w-16" /> Mallige</p>
          <p className="mt-4 max-w-[52ch] text-ground/80">
            A demo salon website by Adithya Baliga, Bengaluru: services with times, and bookings that only offer slots the
            stylist is free for, arriving on the salon's WhatsApp. No booking app, no commission.
          </p>
        </div>
        <div className="text-ground/85">
          <Credits credits={credits} note="Services, stylists and the address are sample content for this demo. The diary is made up." />
        </div>
      </div>
    </footer>
  );
}
