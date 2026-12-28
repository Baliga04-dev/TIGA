import { Card } from '../../components/ui';
import type { SourceBounces } from '../../types';

/** Which kind of address bounces: one line for each place an address can come from. Follow-ups are not counted. */
export function Sources({ rows }: { rows: SourceBounces[] }) {
  return (
    <Card title="Bounces by address source">
      <table className="w-full text-left text-sm">
        <thead className="text-xs text-ink-2">
          <tr>
            <th scope="col" className="pb-2 font-normal">Where the address came from</th>
            <th scope="col" className="pb-2 pl-3 text-right font-normal">Sent</th>
            <th scope="col" className="pb-2 pl-3 text-right font-normal">Bounced</th>
            <th scope="col" className="pb-2 pl-3 text-right font-normal">Replied</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-rule border-t border-rule">
          {rows.map((r) => (
            <tr key={r.source}>
              <th scope="row" className="py-2 font-normal">
                {r.label}
                {r.held && r.waiting > 0 && <span className="block text-xs text-ink-2">{r.waiting} held back until you check the address</span>}
              </th>
              <td className="figure py-2 pl-3 text-right">{r.sent}</td>
              <td className={`figure py-2 pl-3 text-right ${r.bounced ? 'text-flag' : ''}`}>{r.bounced}</td>
              <td className="figure py-2 pl-3 text-right">{r.replies}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}
