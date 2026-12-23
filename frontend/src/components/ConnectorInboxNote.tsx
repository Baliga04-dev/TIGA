import { Link } from 'react-router-dom';
import { Notice } from './ui';

/** Outreach works without Tiga's own Gmail login; only this inbox view needs one, so it isn't an error. */
export function ConnectorInboxNote() {
  return (
    <div className="mb-8">
      <Notice
        tone="info"
        title="Outreach mail is working"
        action={<Link to="/outreach" className="btn btn-secondary btn-sm shrink-0">Open Outreach</Link>}
      >
        Tiga sends approved mail and reads the replies to it through Claude. Showing your whole inbox here needs
        Tiga's own Gmail login, which is optional (steps in Settings).
      </Notice>
    </div>
  );
}
