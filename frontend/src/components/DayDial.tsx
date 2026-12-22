import { useEffect, useState } from 'react';
import type { Reminder } from '../types';

const HALF_DAY_MS = 12 * 3600_000;
const clock = (d: Date) => d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
const hourAngle = (d: Date) => (d.getHours() % 12) * 30 + d.getMinutes() / 2;
const at = (angle: number, r: number) => {
  const a = ((angle - 90) * Math.PI) / 180;
  return [100 + r * Math.cos(a), 100 + r * Math.sin(a)] as const;
};

// The hands swing to the time once per visit to the app, not every time the dashboard opens.
let swung = false;

/**
 * A watch dial for the day: the time, a gold index at each reminder due in the next twelve hours,
 * and a small counter at six o'clock with one mark for every email today's limit allows.
 */
export function DayDial({ sent, cap, reminders }: { sent: number; cap: number; reminders: Reminder[] }) {
  const [now, setNow] = useState(() => new Date());
  const [ready, setReady] = useState(swung);

  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 15_000);
    const frame = requestAnimationFrame(() => {
      swung = true;
      setReady(true);
    });
    return () => {
      clearInterval(timer);
      cancelAnimationFrame(frame);
    };
  }, []);

  const ahead = reminders
    .map((r) => ({ ...r, due: new Date(r.due_at) }))
    .filter((r) => r.due.getTime() >= now.getTime() && r.due.getTime() - now.getTime() < HALF_DAY_MS);
  // Whole turns are kept in the angle so a hand never runs backwards at twelve.
  const minutes = now.getHours() * 60 + now.getMinutes();
  const hour = ready ? minutes / 2 : 305;
  const minute = ready ? minutes * 6 : 60;
  const marks = Math.min(Math.max(cap, 0), 30);

  const label = [
    clock(now),
    `${sent} of ${cap} emails sent today`,
    ahead.length > 0 ? `${ahead.length} reminder${ahead.length === 1 ? '' : 's'} in the next 12 hours` : '',
  ].filter(Boolean).join(', ');

  return (
    <div className="dial w-44 shrink-0 xl:w-36 min-[1420px]:w-44" role="img" aria-label={label}>
      <div className="dial-face">
        <svg viewBox="0 0 200 200" className="block size-full" aria-hidden="true">
          {Array.from({ length: 60 }, (_, i) => {
            const [x1, y1] = at(i * 6, 95);
            const [x2, y2] = at(i * 6, i % 5 === 0 ? 90 : 92);
            return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} stroke="#39415a" strokeWidth={i % 5 === 0 ? 1.6 : 0.8} />;
          })}
          {[1, 2, 4, 5, 7, 8, 10, 11].map((h) => (
            <g key={h} transform={`rotate(${h * 30} 100 100)`}>
              <rect x="97.6" y="16" width="4.8" height="17" rx="0.8" fill="#5a6379" />
              <rect x="97.6" y="16" width="2.1" height="17" rx="0.8" fill="#f8fafc" />
            </g>
          ))}
          <g fill="#232a42" fontFamily="Jost, sans-serif" fontWeight="500" fontSize="24" textAnchor="middle">
            <text x="100" y="37">12</text>
            <text x="167" y="108.5">3</text>
            <text x="33" y="108.5">9</text>
          </g>

          <circle cx="100" cy="146" r="24" fill="#c9d0da" stroke="#9aa3b3" strokeWidth="0.8" />
          <circle cx="100" cy="146" r="23" fill="none" stroke="#ffffff" strokeOpacity="0.7" strokeWidth="0.8" />
          {Array.from({ length: marks }, (_, i) => (
            <line key={i} x1="100" y1="126" x2="100" y2="133" transform={`rotate(${(i * 360) / marks} 100 146)`}
              stroke={i < sent ? '#2b3f8a' : '#8b94a6'} strokeWidth={i < sent ? 4 : 2} strokeLinecap="round" />
          ))}

          {ahead.map((r) => (
            <g key={r.id} transform={`rotate(${hourAngle(r.due)} 100 100)`}>
              <title>{`${clock(r.due)}, ${r.text}`}</title>
              <path d="M100 15.5 L95 4.5 H105 Z" fill="#c4933c" stroke="#7d5a1e" strokeWidth="0.8" strokeLinejoin="round" />
            </g>
          ))}

          <g style={{ filter: 'drop-shadow(0 2px 1.5px rgb(20 26 60 / 0.4))' }}>
            <path className="dial-hand" style={{ transform: `rotate(${hour}deg)` }} d="M96.6 112 L95.6 62 L100 50 L104.4 62 L103.4 112 Z" fill="#2b3f8a" stroke="#1c2a63" strokeWidth="0.6" />
            <path className="dial-hand" style={{ transform: `rotate(${minute}deg)` }} d="M97.6 116 L97 34 L100 20 L103 34 L102.4 116 Z" fill="#35499b" stroke="#1c2a63" strokeWidth="0.6" />
            <circle cx="100" cy="100" r="5.5" fill="#2b3f8a" stroke="#1c2a63" strokeWidth="0.6" />
            <circle cx="100" cy="100" r="2" fill="#dfe4ec" />
          </g>
        </svg>
      </div>
    </div>
  );
}
