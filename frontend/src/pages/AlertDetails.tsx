import { ArrowLeft, ExternalLink, RefreshCw } from 'lucide-react';
import { useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  Select,
  SeverityBadge,
  Spinner,
  StatusBadge,
} from '../components/ui';
import { useOrg } from '../context/OrgContext';
import { useAsync } from '../hooks/useAsync';
import { getAlertTimeline, updateAlertStatus } from '../services/alerts';
import { formatAbsolute, formatRelative } from '../lib/format';
import type { AlertStatusUpdate } from '../types/api';

const TRANSITION_OPTIONS: { value: AlertStatusUpdate; label: string }[] = [
  { value: 'acknowledged', label: 'Acknowledged' },
  { value: 'investigating', label: 'Investigating' },
  { value: 'resolved', label: 'Resolved' },
  { value: 'false_positive', label: 'False positive' },
];

// ---------------------------------------------------------------------------
// Entry point
// ---------------------------------------------------------------------------
export default function AlertDetails() {
  const { selectedOrg, loading: orgLoading } = useOrg();
  const { id } = useParams<{ id: string }>();

  if (orgLoading) {
    return (
      <div className="h-full flex items-center justify-center">
        <Spinner />
      </div>
    );
  }
  if (!selectedOrg) {
    return (
      <div className="p-8">
        <EmptyState
          title="No organization selected"
          description="Create or select an organization from the sidebar to view alerts."
        />
      </div>
    );
  }
  if (!id) {
    return (
      <div className="p-8">
        <EmptyState title="Alert not found" />
      </div>
    );
  }
  return <AlertDetailsContent orgId={selectedOrg.id} alertId={id} />;
}

// ---------------------------------------------------------------------------
// Data-driven content
// ---------------------------------------------------------------------------
function AlertDetailsContent({
  orgId,
  alertId,
}: {
  orgId: string;
  alertId: string;
}) {
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? '/alerts';

  const { data, error, loading, refresh } = useAsync(
    () => getAlertTimeline(orgId, alertId),
    [orgId, alertId],
  );

  function handleBack() {
    // If we arrived from the list (state present), pop history to preserve
    // the exact URL with filters. Otherwise fall back to the plain list.
    if (location.state) navigate(-1);
    else navigate(from);
  }

  if (loading && !data) {
    return (
      <div className="h-full flex items-center justify-center">
        <Spinner />
      </div>
    );
  }
  if (error) {
    return (
      <div className="p-8 max-w-6xl">
        <button
          onClick={handleBack}
          className="text-xs text-slate-400 hover:text-slate-200 flex items-center gap-1 mb-4"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Back
        </button>
        <ErrorState message={error} />
      </div>
    );
  }
  if (!data) return null;

  const { alert, items } = data;

  return (
    <div className="p-8 max-w-6xl">
      <div className="flex items-center justify-between mb-4">
        <button
          onClick={handleBack}
          className="text-xs text-slate-400 hover:text-slate-200 flex items-center gap-1"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Back
        </button>
        <Button variant="ghost" onClick={refresh} disabled={loading}>
          <RefreshCw
            className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`}
          />
          Refresh
        </Button>
      </div>

      <header className="mb-6">
        <div className="flex items-center gap-2 mb-2 flex-wrap">
          <SeverityBadge severity={alert.severity} />
          <StatusBadge status={alert.status} />
          <span className="text-xs font-mono text-slate-500">
            {alert.rule_code}
          </span>
        </div>
        <h1 className="text-2xl font-semibold text-slate-100">{alert.title}</h1>
        {alert.description && (
          <p className="text-sm text-slate-400 mt-1.5 leading-relaxed">
            {alert.description}
          </p>
        )}
      </header>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 mb-6">
        <SummaryCard alert={alert} />
        <StatusPanel
          orgId={orgId}
          alertId={alert.id}
          currentStatus={alert.status}
          onUpdated={refresh}
        />
      </div>

      <TimelineCard items={items} totalEvidence={alert.event_count} />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Summary card — one-glance investigation facts
// ---------------------------------------------------------------------------
function SummaryCard({
  alert,
}: {
  alert: {
    source_ip: string | null;
    username: string | null;
    first_seen: string;
    last_seen: string;
    event_count: number;
    rule_code: string;
    created_at: string;
  };
}) {
  return (
    <Card className="p-5 lg:col-span-2">
      <h2 className="text-sm font-medium text-slate-200 mb-3">Investigation</h2>
      <dl className="grid grid-cols-2 gap-x-6 gap-y-3 text-xs">
        <div>
          <dt className="text-slate-500">Source IP</dt>
          <dd className="font-mono text-slate-200 mt-0.5 break-all">
            {alert.source_ip ?? '—'}
          </dd>
        </div>
        <div>
          <dt className="text-slate-500">Account</dt>
          <dd className="text-slate-200 mt-0.5">{alert.username ?? '—'}</dd>
        </div>
        <div>
          <dt className="text-slate-500">First seen</dt>
          <dd className="text-slate-200 mt-0.5">
            {formatAbsolute(alert.first_seen)}
          </dd>
        </div>
        <div>
          <dt className="text-slate-500">Last seen</dt>
          <dd className="text-slate-200 mt-0.5">
            {formatAbsolute(alert.last_seen)}
          </dd>
        </div>
        <div>
          <dt className="text-slate-500">Evidence events</dt>
          <dd className="text-slate-200 mt-0.5">{alert.event_count}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Rule</dt>
          <dd className="font-mono text-slate-200 mt-0.5">{alert.rule_code}</dd>
        </div>
      </dl>
      <div className="mt-4 pt-3 border-t border-surface-700 text-[11px] text-slate-500">
        Alert created {formatRelative(alert.created_at)}
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Status update panel — explicit Save, no auto-commit
// ---------------------------------------------------------------------------
function StatusPanel({
  orgId,
  alertId,
  currentStatus,
  onUpdated,
}: {
  orgId: string;
  alertId: string;
  currentStatus: string;
  onUpdated: () => void;
}) {
  // Initial value: current status, unless it's "new" (which cannot be
  // re-selected). Empty string when current is "new" renders the disabled
  // placeholder option and forces the analyst to pick a transition.
  const [selected, setSelected] = useState<AlertStatusUpdate | ''>(
    currentStatus === 'new' ? '' : (currentStatus as AlertStatusUpdate),
  );
  const [updating, setUpdating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedAt, setSavedAt] = useState<number | null>(null);

  const isChanged = selected !== '' && selected !== currentStatus;

  async function commit() {
    if (!isChanged) return;
    setUpdating(true);
    setError(null);
    setSavedAt(null);
    try {
      await updateAlertStatus(orgId, alertId, selected);
      setSavedAt(Date.now());
      onUpdated();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Update failed');
    } finally {
      setUpdating(false);
    }
  }

  function reset() {
    setSelected(currentStatus === 'new' ? '' : (currentStatus as AlertStatusUpdate));
    setError(null);
  }

  return (
    <Card className="p-5">
      <h2 className="text-sm font-medium text-slate-200 mb-3">Update status</h2>
      <Select
        label="New status"
        value={selected}
        onChange={(e) => {
          setSelected(e.target.value as AlertStatusUpdate | '');
          setSavedAt(null);
        }}
        disabled={updating}
      >
        {currentStatus === 'new' && (
          <option value="" disabled>
            Select an action…
          </option>
        )}
        {TRANSITION_OPTIONS.map((opt) => (
          <option key={opt.value} value={opt.value}>
            {opt.label}
          </option>
        ))}
      </Select>

      {error && (
        <div className="mt-2 text-xs text-red-300 bg-red-500/10 border border-red-500/30 rounded px-2.5 py-1.5">
          {error}
        </div>
      )}
      {savedAt && !error && (
        <div className="mt-2 text-xs text-emerald-300 bg-emerald-500/10 border border-emerald-500/30 rounded px-2.5 py-1.5">
          Status updated
        </div>
      )}

      <div className="mt-3 flex gap-2">
        <Button
          onClick={commit}
          disabled={!isChanged || updating}
          className="flex-1"
        >
          {updating ? 'Saving…' : 'Save'}
        </Button>
        {isChanged && !updating && (
          <Button variant="ghost" onClick={reset}>
            Cancel
          </Button>
        )}
      </div>

      <div className="mt-3 text-[11px] text-slate-500">
        Status changes are auditable workflow decisions — choose deliberately.
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Evidence timeline
// ---------------------------------------------------------------------------
function TimelineCard({
  items,
  totalEvidence,
}: {
  items: {
    event: {
      id: string;
      event_type: string;
      event_timestamp: string;
      severity: 'info' | 'low' | 'medium' | 'high' | 'critical';
      username: string | null;
      source_ip: string | null;
      hostname: string | null;
      message: string | null;
    };
  }[];
  totalEvidence: number;
}) {
  return (
    <Card>
      <CardHeader
        title={`Evidence timeline · ${items.length} of ${totalEvidence} event${totalEvidence === 1 ? '' : 's'}`}
      />
      {items.length === 0 ? (
        <EmptyState
          title="No evidence events linked"
          description="The detection rule matched, but no event references were persisted."
        />
      ) : (
        <ol className="relative border-l border-surface-700 ml-5 my-4 mr-5">
          {items.map(({ event }) => (
            <li key={event.id} className="mb-5 ml-6 relative">
              <span className="absolute -left-[27px] mt-1.5 w-3 h-3 rounded-full bg-emerald-500/50 border border-emerald-400" />
              <div className="flex items-start justify-between gap-3 flex-wrap">
                <div className="min-w-0 flex-1">
                  <div className="text-[11px] font-mono text-slate-500">
                    {formatAbsolute(event.event_timestamp)}
                  </div>
                  <div className="mt-1 flex items-center gap-2 flex-wrap">
                    <span className="text-sm font-mono text-slate-200">
                      {event.event_type}
                    </span>
                    <SeverityBadge severity={event.severity} />
                  </div>
                  {(event.username ||
                    event.source_ip ||
                    event.hostname) && (
                    <div className="mt-1 text-xs text-slate-400 flex flex-wrap gap-x-3 gap-y-0.5">
                      {event.username && (
                        <span>
                          user:{' '}
                          <span className="font-mono text-slate-300">
                            {event.username}
                          </span>
                        </span>
                      )}
                      {event.source_ip && (
                        <span>
                          from:{' '}
                          <span className="font-mono text-slate-300">
                            {event.source_ip}
                          </span>
                        </span>
                      )}
                      {event.hostname && (
                        <span>
                          host:{' '}
                          <span className="font-mono text-slate-300">
                            {event.hostname}
                          </span>
                        </span>
                      )}
                    </div>
                  )}
                  {event.message && (
                    <div className="mt-1.5 text-xs text-slate-500 font-mono break-all">
                      {event.message}
                    </div>
                  )}
                </div>
                {event.source_ip && (
                  <Link
                    to={`/events?ip=${encodeURIComponent(event.source_ip)}`}
                    className="text-xs text-emerald-400 hover:underline flex items-center gap-1 whitespace-nowrap flex-shrink-0"
                  >
                    Context <ExternalLink className="w-3 h-3" />
                  </Link>
                )}
              </div>
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}