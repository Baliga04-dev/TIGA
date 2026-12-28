import type { ReactNode } from 'react';
import type { AgentId, DeskState } from '../../types';

/**
 * A desk behind glass with a small steel automaton at it, after the writing machines watchmakers used to build.
 * The lamp and the moving part run only while `state` is "working"; an agent that is switched off has left its chair.
 * Colours are fixed, like the dashboard's dial: it is an object, not a surface, so it looks the same in both themes.
 * The movement is in index.css (.bench).
 */
export function Bench({ agent, state, pile }: { agent: AgentId; state: DeskState; pile: number }) {
  const { head, tool } = LOOKS[agent];
  const sheets = Math.min(pile, 9);
  return (
    <svg className="bench block w-full" data-lit={state === 'working'} viewBox="0 0 240 128" aria-hidden="true">
      <rect width="240" height="128" fill="url(#bench-wall)" />
      <g className="bench-glow">
        <ellipse cx="120" cy="92" rx="112" ry="62" fill="url(#bench-pool)" />
        <path d="M66 35 L46 100 H176 L78 29 Z" fill="url(#bench-beam)" />
      </g>

      {/* the chair stays, whoever is in it */}
      <rect x="98" y="50" width="44" height="50" rx="9" fill="#141b3d" stroke="#5a6690" strokeWidth="1" />
      {state !== 'off' && (
        <g className="bench-figure">
          <path d="M88 100 C88 78 98 68 112 66 H128 C142 68 152 78 152 100 Z" fill="url(#bench-body)" stroke="#2a3355" strokeWidth="0.8" />
          <path d="M120 68 V100" stroke="#2a3355" strokeOpacity="0.35" strokeWidth="0.8" />
          {[78, 87].map((y) => <circle key={y} cx="120" cy={y} r="1.3" fill="#4a5678" />)}
          <g className="bench-head">
            <rect x="115" y="58" width="10" height="9" rx="2" fill="#7d889e" />
            <circle cx="120" cy="46" r="15" fill="url(#bench-ball)" stroke="#2a3355" strokeWidth="0.6" />
            <g className="bench-eyes" fill="#1a2146">
              <rect x="112.6" y="45" width="3.4" height="5" rx="1.7" />
              <rect x="124" y="45" width="3.4" height="5" rx="1.7" />
            </g>
            {head}
          </g>
        </g>
      )}

      {/* desk, lamp and the work still waiting */}
      <rect x="8" y="98" width="224" height="6" rx="1.5" fill="url(#bench-steel)" />
      <rect x="14" y="104" width="212" height="24" fill="url(#bench-front)" />
      <g fill="none" stroke="url(#bench-arm)" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
        <path d="M34 97 L28 62 L58 32" />
      </g>
      <rect x="24" y="94.5" width="20" height="4" rx="2" fill="#9aa5b8" />
      <path d="M54 24 L82 30 L66 42 L50 34 Z" fill="url(#bench-steel)" stroke="#39436a" strokeWidth="0.6" />
      <path className="bench-bulb" d="M80 30.5 L66.5 40.5" stroke="#f4f8ff" strokeWidth="3" strokeLinecap="round" />
      {Array.from({ length: sheets }, (_, i) => (
        <rect key={i} x={194 + (i % 3)} y={95.4 - i * 2.6} width="28" height="2" rx="0.5" fill={i % 2 ? '#c3ccda' : '#eef2f7'} />
      ))}
      {sheets === 0 && <path d="M194 92 V97.4 H224 V92" fill="none" stroke="#8d98ad" strokeWidth="1.4" />}

      {state !== 'off' && <g className="bench-tool">{tool}</g>}
      <rect className="bench-dark" width="240" height="128" fill="#0b1029" />
    </svg>
  );
}

const paper = <path d="M92 97 L98 84 H146 L142 97 Z" fill="#eef2f7" stroke="#aeb9ca" strokeWidth="0.6" />;
const hand = (x: number, y: number) => <circle cx={x} cy={y} r="3.6" fill="url(#bench-ball)" stroke="#2a3355" strokeWidth="0.5" />;

/** What sets each one apart: what it wears, and the one part of its work that moves. */
const LOOKS: Record<AgentId, { head: ReactNode; tool: ReactNode }> = {
  analyst: {   // a wide-brimmed hat, and a pin that goes from street to street
    head: (
      <>
        <path d="M108 37 C108 25 132 25 132 37 Z" fill="url(#bench-dim)" />
        <ellipse cx="120" cy="37.5" rx="23" ry="3.6" fill="url(#bench-steel)" stroke="#39436a" strokeWidth="0.5" />
      </>
    ),
    tool: (
      <>
        <path d="M78 97 L88 82 L108 86 L128 82 L148 86 L160 97 Z" fill="#e6ebf3" stroke="#aeb9ca" strokeWidth="0.6" />
        <path d="M108 86 L104 97 M128 82 L130 97" stroke="#b9c3d3" strokeWidth="0.7" />
        <path d="M84 94 C98 86 112 96 126 89 S146 90 154 95" fill="none" stroke="#4d67b8" strokeWidth="1.2" />
        <g className="bench-pin">
          <path d="M98 91 C92 82 94 76 98 76 S104 82 98 91 Z" fill="#b8384c" stroke="#6d1726" strokeWidth="0.5" />
          <circle cx="98" cy="80" r="1.6" fill="#fff" />
        </g>
      </>
    ),
  },
  writer: {   // hair in a bun, and a pen that fills the line
    head: (
      <>
        <circle cx="120" cy="27.5" r="5.5" fill="url(#bench-dim)" />
        <path d="M105 43 C106 27 134 27 135 43 C128 36 112 36 105 43 Z" fill="url(#bench-dim)" />
      </>
    ),
    tool: (
      <>
        {paper}
        <path d="M101 87 H140" stroke="#8c9ab8" strokeWidth="1" />
        <path className="bench-line" d="M99 91.5 H138" stroke="#2b3f8a" strokeWidth="1.5" />
        <g className="bench-pen">
          <path d="M99 91 L108 74" stroke="#1f2c63" strokeWidth="2.6" strokeLinecap="round" />
          <path d="M107 77 C109 68 115 64 120 63 C118 70 114 75 108.6 78 Z" fill="#dfe6f2" stroke="#8d98ad" strokeWidth="0.5" />
          {hand(104, 83)}
        </g>
      </>
    ),
  },
  nera: {   // a monocle, and a glass that reads along the lines
    head: (
      <>
        <path d="M105 42 C107 28 133 28 135 42 C126 40 124 33 105 42 Z" fill="url(#bench-dim)" />
        <circle cx="125.7" cy="47.5" r="5.4" fill="#cfe0ff" fillOpacity="0.25" stroke="#2a3355" strokeWidth="1.3" />
        <path d="M131 48.5 C134 54 132 60 129 64" fill="none" stroke="#2a3355" strokeWidth="0.8" />
      </>
    ),
    tool: (
      <>
        {paper}
        <path d="M101 87 H141 M100 90.5 H139 M98 94 H128" stroke="#8c9ab8" strokeWidth="1" />
        <g className="bench-glass">
          <path d="M112 90 L121 97" stroke="#1f2c63" strokeWidth="3" strokeLinecap="round" />
          <circle cx="106" cy="86" r="8" fill="#dbe8ff" fillOpacity="0.55" stroke="url(#bench-steel)" strokeWidth="2.4" />
          {hand(121, 97)}
        </g>
      </>
    ),
  },
  mailer: {   // a postman's cap, and a stamp that comes down on the envelope
    head: (
      <>
        <path d="M105 38 C104 27 136 27 135 38 Z" fill="#2b3f8a" stroke="#1c2a63" strokeWidth="0.6" />
        <path d="M107 38 H133 C136 41 131 43 120 43 S104 41 107 38 Z" fill="#18224f" />
        <rect x="116.5" y="31" width="7" height="4.6" rx="0.8" fill="url(#bench-steel)" />
      </>
    ),
    tool: (
      <>
        <rect x="92" y="82" width="38" height="15" rx="1" fill="#eef2f7" stroke="#aeb9ca" strokeWidth="0.6" />
        <path d="M92.5 82.5 L111 91 L129.5 82.5" fill="none" stroke="#9aa6ba" strokeWidth="0.9" />
        <rect x="122" y="84" width="5.5" height="6" fill="#4d67b8" />
        <g className="bench-stamp">
          <rect x="136" y="70" width="6" height="14" rx="3" fill="#1f2c63" />
          <rect x="131.5" y="83" width="15" height="6" rx="1.4" fill="url(#bench-steel)" stroke="#39436a" strokeWidth="0.5" />
          {hand(139, 74)}
        </g>
      </>
    ),
  },
  rnd: {   // round spectacles, and a page that turns
    head: (
      <>
        <path d="M105 43 C105 26 135 26 135 43 C131 35 124 34 120 37 C116 34 109 35 105 43 Z" fill="url(#bench-dim)" />
        <g fill="#cfe0ff" fillOpacity="0.2" stroke="#2a3355" strokeWidth="1.2">
          <circle cx="114.3" cy="47.5" r="5" />
          <circle cx="125.7" cy="47.5" r="5" />
        </g>
        <path d="M119.3 47 H120.7" stroke="#2a3355" strokeWidth="1.2" />
      </>
    ),
    tool: (
      <>
        <path d="M84 96 C94 90 110 90 120 95 C130 90 146 90 156 96 V84 C146 78 130 78 120 83 C110 78 94 78 84 84 Z" fill="#eef2f7" stroke="#aeb9ca" strokeWidth="0.7" />
        <path d="M91 85.5 C98 83 107 83 114 85.5 M91 89.5 C98 87 107 87 114 89.5 M126 85.5 C133 83 142 83 149 85.5 M126 89.5 C133 87 142 87 149 89.5" fill="none" stroke="#8c9ab8" strokeWidth="1" />
        <path className="bench-page" d="M120 95 C130 90 146 90 156 96 V84 C146 78 130 78 120 83 Z" fill="#d5deeb" stroke="#9aa6ba" strokeWidth="0.7" />
      </>
    ),
  },
  dev: {   // a hard hat, and a hammer on the block
    head: (
      <>
        <path d="M106 39 C106 24 134 24 134 39 Z" fill="url(#bench-steel)" stroke="#39436a" strokeWidth="0.6" />
        <rect x="117.4" y="26" width="5.2" height="13" rx="2" fill="#8d98ad" />
        <rect x="102.5" y="37.5" width="35" height="3.4" rx="1.7" fill="#9aa5b8" />
      </>
    ),
    tool: (
      <>
        <path d="M88 97 L92 82 H118 L122 97 Z" fill="url(#bench-dim)" stroke="#39436a" strokeWidth="0.6" />
        <path d="M94 86 H116 M92.8 91 H118" stroke="#39436a" strokeOpacity="0.5" strokeWidth="0.8" />
        <g className="bench-sparks" stroke="#dbe8ff" strokeWidth="1.3" strokeLinecap="round">
          <path d="M101 78 L97 72 M106 77 V70 M111 78 L115 72" />
        </g>
        <g className="bench-hammer">
          <path d="M146 92 L113 77" stroke="#1f2c63" strokeWidth="3.2" strokeLinecap="round" />
          <rect x="101" y="70.5" width="12" height="11" rx="1.6" transform="rotate(24 107 76)" fill="url(#bench-steel)" stroke="#39436a" strokeWidth="0.5" />
          {hand(143, 90.5)}
        </g>
      </>
    ),
  },
  tester: {   // an eyeshade, and scales that weigh what is claimed
    head: (
      <>
        <path d="M105.5 41 C109 35 131 35 134.5 41" fill="none" stroke="#39436a" strokeWidth="3" />
        <path d="M104 41 H136 C133 46 107 46 104 41 Z" fill="#4d67b8" fillOpacity="0.85" stroke="#1c2a63" strokeWidth="0.5" />
      </>
    ),
    tool: (
      <>
        <path d="M120 97 V76" stroke="url(#bench-arm)" strokeWidth="2.6" />
        <rect x="108" y="95" width="24" height="3" rx="1.5" fill="#aab4c6" />
        <g className="bench-beam">
          <path d="M94 76 H146" stroke="#dfe5ee" strokeWidth="2.2" strokeLinecap="round" />
          <circle cx="120" cy="76" r="2.4" fill="#2b3f8a" />
          <path d="M95 76 L89 88 M95 76 L101 88 M145 76 L139 88 M145 76 L151 88" stroke="#aab4c6" strokeWidth="0.8" />
          <path d="M86.5 88 H103.5 C102 93 88 93 86.5 88 Z M136.5 88 H153.5 C152 93 138 93 136.5 88 Z" fill="url(#bench-steel)" stroke="#39436a" strokeWidth="0.5" />
        </g>
      </>
    ),
  },
  manager: {   // a bow tie, and a counting frame for the day's numbers
    head: (
      <>
        <path d="M105 42 C106 27 134 27 135 42 C130 34 116 33 111 36 C108 37 106 39 105 42 Z" fill="url(#bench-dim)" />
        <path d="M120 66 L111 61.5 V70.5 Z M120 66 L129 61.5 V70.5 Z" fill="#2b3f8a" stroke="#1c2a63" strokeWidth="0.6" />
        <circle cx="120" cy="66" r="1.8" fill="#dfe5ee" />
      </>
    ),
    tool: (
      <>
        <rect x="90" y="75" width="60" height="22" rx="2" fill="#18224f" fillOpacity="0.55" stroke="url(#bench-steel)" strokeWidth="2.4" />
        <path d="M92 81 H148 M92 86 H148 M92 91 H148" stroke="#8d98ad" strokeWidth="0.8" />
        {[81, 86, 91].map((y, row) => (
          <g key={y} className="bench-beads" style={{ animationDelay: `${row * -0.7}s` }} fill="url(#bench-ball)" stroke="#39436a" strokeWidth="0.4">
            {[0, 1, 2, 3].map((i) => <ellipse key={i} cx={97 + i * 5} cy={y} rx="2.2" ry="2.3" />)}
          </g>
        ))}
      </>
    ),
  },
};

/** The metals every bench is made of. One copy for the page. */
export function BenchMetals() {
  return (
    <svg width="0" height="0" className="absolute" aria-hidden="true">
      <defs>
        <linearGradient id="bench-wall" x1="0" y1="0" x2="0.35" y2="1">
          <stop offset="0" stopColor="#2c3a76" /><stop offset="0.55" stopColor="#1c2650" /><stop offset="1" stopColor="#1f1b42" />
        </linearGradient>
        <radialGradient id="bench-pool"><stop offset="0" stopColor="#b9cdff" stopOpacity="0.42" /><stop offset="1" stopColor="#b9cdff" stopOpacity="0" /></radialGradient>
        <linearGradient id="bench-beam" x1="0" y1="0" x2="0.4" y2="1">
          <stop offset="0" stopColor="#eef4ff" stopOpacity="0.55" /><stop offset="1" stopColor="#cfdcff" stopOpacity="0.02" />
        </linearGradient>
        <linearGradient id="bench-steel" x1="0" y1="0" x2="1" y2="0.3">
          <stop offset="0" stopColor="#a3adbd" /><stop offset="0.25" stopColor="#f8fafc" /><stop offset="0.55" stopColor="#8f9aad" /><stop offset="0.8" stopColor="#e6ebf2" /><stop offset="1" stopColor="#9aa5b6" />
        </linearGradient>
        <linearGradient id="bench-dim" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#8b96ad" /><stop offset="0.5" stopColor="#56617f" /><stop offset="1" stopColor="#3c4666" />
        </linearGradient>
        <linearGradient id="bench-arm" gradientUnits="userSpaceOnUse" x1="24" y1="0" x2="150" y2="0">
          <stop offset="0" stopColor="#dfe5ee" /><stop offset="1" stopColor="#8d98ad" />
        </linearGradient>
        <linearGradient id="bench-body" x1="0" y1="0" x2="1" y2="0.2">
          <stop offset="0" stopColor="#7884a0" /><stop offset="0.3" stopColor="#e9eef5" /><stop offset="0.6" stopColor="#a7b2c6" /><stop offset="1" stopColor="#626e8c" />
        </linearGradient>
        <radialGradient id="bench-ball" cx="0.36" cy="0.3" r="0.8">
          <stop offset="0" stopColor="#ffffff" /><stop offset="0.45" stopColor="#ccd5e2" /><stop offset="1" stopColor="#7a86a0" />
        </radialGradient>
        <linearGradient id="bench-front" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#0f1636" /><stop offset="0.2" stopColor="#2a3670" /><stop offset="1" stopColor="#1a2350" />
        </linearGradient>
      </defs>
    </svg>
  );
}
