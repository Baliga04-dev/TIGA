import { useState } from 'react';
import { Check, X } from 'lucide-react';
import { Card } from '../../components/ui';
import { Rich } from '../../components/Rich';
import { api } from '../../services/api';
import type { DevStatus, Issue } from '../../types';

const line = (body: string, name: string) => new RegExp(`^${name}: (.+)$`, 'm').exec(body)?.[1] ?? '';

/**
 * What the research bot found and wants a yes or no on. One click settles each. Nothing is built or done before that:
 * a yes to a change can start the Dev bot, a yes to an idea puts its first step on the owner's reminders.
 */
export function Suggestions({ items, dev, onDone, onError }: {
  items: Issue[];
  dev: DevStatus | null;
  onDone: (message: string) => void;
  onError: (message: string) => void;
}) {
  const [busy, setBusy] = useState<number | null>(null);
  const canBuild = !!dev?.ready && !dev.busy && dev.runs_today < dev.daily_limit;

  const decide = async (issue: Issue, yes: boolean, build = false) => {
    setBusy(issue.id);
    try {
      await api.transitionIssue(issue.id, yes ? 'approved' : 'rejected');
      if (!yes) return onDone(`Rejected #${issue.id}. The bot will stay away from ideas like it.`);
      if (issue.kind === 'idea') return onDone(`Approved #${issue.id}. Its first step is on your reminders for tomorrow at 10:00.`);
      if (!build) return onDone(`Approved #${issue.id}. It is on the board below, ready for the Dev bot.`);
      try {
        await api.runDev(issue.id);
        onDone(`Approved #${issue.id}. The Dev bot is building it and will open a draft pull request.`);
      } catch (e) {
        onDone(`Approved #${issue.id}, but the Dev bot could not start: ${e instanceof Error ? e.message : 'unknown reason'}`);
      }
    } catch (e) {
      onError(e instanceof Error ? e.message : 'That change was refused');
    } finally {
      setBusy(null);
    }
  };

  return (
    <Card title={`Suggestions for you (${items.length})`} className="mb-8">
      {items.length === 0 ? (
        <p className="text-sm text-ink-2">You have decided on everything. The research bot looks for more on its next daily run.</p>
      ) : (
        <ul className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {items.map((issue) => {
            const benefit = line(issue.body, 'Benefit') || line(issue.body, 'Why');
            const effort = line(issue.body, 'Effort');
            return (
              <li key={issue.id} className="pane flex flex-col rounded-lg p-4 text-sm">
                <p className="flex flex-wrap items-center gap-2">
                  <span className="font-medium">#{issue.id} {issue.title}</span>
                  <span className={issue.kind === 'idea' ? 'badge badge-amber' : 'badge badge-blue'}>{issue.kind === 'idea' ? 'for you to do' : 'for the Dev bot'}</span>
                  {effort && <span className="badge badge-gray">effort {effort}</span>}
                </p>
                {benefit && <p className="mt-1 break-words text-ink-2">{benefit}</p>}
                {issue.dev_note && <p className="mt-2 break-words font-medium">{issue.dev_note}</p>}
                <details className="mt-2">
                  <summary className="cursor-pointer font-medium">Why, first step and sources</summary>
                  <Rich text={issue.body} />
                </details>
                <div className="mt-auto flex flex-wrap gap-2 pt-3">
                  {issue.kind !== 'idea' && canBuild && (
                    <button className="btn btn-primary btn-sm" disabled={busy !== null} onClick={() => decide(issue, true, true)}>
                      <Check className="size-4" aria-hidden="true" /> Approve and build <span className="sr-only">#{issue.id}</span>
                    </button>
                  )}
                  <button className={issue.kind !== 'idea' && canBuild ? 'btn btn-secondary btn-sm' : 'btn btn-primary btn-sm'}
                    disabled={busy !== null} onClick={() => decide(issue, true)}>
                    {issue.kind !== 'idea' && canBuild ? 'Approve for later' : <><Check className="size-4" aria-hidden="true" /> Approve</>}
                    {' '}<span className="sr-only">#{issue.id}</span>
                  </button>
                  <button className="btn btn-ghost btn-sm" disabled={busy !== null} onClick={() => decide(issue, false)}>
                    <X className="size-4" aria-hidden="true" /> Reject <span className="sr-only">#{issue.id}</span>
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}
