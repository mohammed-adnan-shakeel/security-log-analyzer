import { RefreshCw, Server } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  SeverityBadge,
  Spinner,
} from '../components/ui';
import { useOrg } from '../context/OrgContext';
import { useAsync } from '../hooks/useAsync';
import { listEvents } from '../services/events';
import { listSources } from '../services/sources';

const EVENTS_POLL_MS = 5_000;
const SOURCES_POLL_MS = 30_000;
const RECENT_THRESHOLD_MS = 10_000;
const MAX_EVENTS = 100;

// ---------------------------------------------------------------------------
// Entry point
// ---------------------------------------------------------------------------
export default function LiveMonitoring() {
  const { selectedOrg, loading: orgLoading } = useOrg();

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
          description="Create or select an organization from the sidebar to start monitoring."
        />
      </div>
    );
  }
  return <LiveMonitoringContent orgId={selectedOrg.id} />;
}

// ---------------------------------------------------------------------------
// Data-driven page
// ---------------------------------------------------------------------------
function LiveMonitoringContent({ orgId }: { orgId: string }) {
  const events = useAsync(
    () => listEvents(orgId, { limit: MAX_EVENTS }),
    [orgId],
    { pollMs: EVENTS_POLL_MS },
  );
  const sources = useAsync(() => listSources(orgId), [orgId], {
    pollMs: SOURCES_POLL_MS,
  });

  // "Last refreshed" tracks successful event fetches only — that's what
  // the user cares about on this page.
  const [lastRefreshAt, setLastRefreshAt] = useState<Date | null>(null);
  useEffect(() => {
    if (events.data) setLastRefreshAt(new Date());
  }, [events.data]);

  const items = events.data?.items ?? [];
  const total = events.data?.total ?? 0;
  const sourcesOnline =
    sources.data?.filter((s) => s.status === 'online').length ?? 0;
  const sourcesTotal = sources.data?.length ?? 0;
  const sourcesLoading = sources.loading && sources.data === null;
  const sourcesErrored = sources.error !== null;

  const handleManualRefresh = () => {
    events.refresh();
    sources.refresh();
  };

  return (
    <div className="p-8 max-w-7xl">
      <header className="mb-6 flex items-end justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-2xl font-semibold text-slate-100">Live Monitoring</h1>
          <p className="text-sm text-slate-400 mt-1">
            Incoming security events · auto-refreshes every{' '}
            {EVENTS_POLL_MS / 1000}s
          </p>
        </div>
        <div className="flex items-center gap-3 flex-wrap">
          <SourcesPill
            online={sourcesOnline}
            total={sourcesTotal}
            loading={sourcesLoading}
            errored={sourcesErrored}
          />
          <StreamingIndicator active={sourcesOnline > 0} />
          <Button
            variant="ghost"
            onClick={handleManualRefresh}
            disabled={events.loading}
          >
            <RefreshCw
              className={`w-4 h-4 ${events.loading ? 'animate-spin' : ''}`}
            />
            Refresh
          </Button>
        </div>
      </header>

      {events.error && <ErrorState message={events.error} />}

      <Card>
        <CardHeader
          title={`Live event feed · ${items.length} shown, ${total} total`}
          action={
            lastRefreshAt && (
              <span className="text-[11px] text-slate-500">
                Updated {lastRefreshAt.toLocaleTimeString()}
              </span>
            )
          }
        />
        {events.loading && items.length === 0 ? (
          <Spinner />
        ) : items.length === 0 ? (
          <EmptyState
            title="No events received yet"
            description="Connect a collector or upload historical logs to see events here."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-xs text-slate-500 uppercase tracking-wider border-b border-surface-700">
                <tr>
                  <th className="text-left px-4 py-2 font-medium w-24">Time</th>
                  <th className="text-left px-4 py-2 font-medium">Type</th>
                  <th className="text-left px-4 py-2 font-medium">Source IP</th>
                  <th className="text-left px-4 py-2 font-medium">User</th>
                  <th className="text-left px-4 py-2 font-medium">Host</th>
                  <th className="text-left px-4 py-2 font-medium">Severity</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-surface-700">
                {items.map((ev) => {
                  const isRecent = isRecentEvent(ev.event_timestamp);
                  return (
                    <tr
                      key={ev.id}
                      className={`transition-colors ${
                        isRecent ? 'bg-emerald-500/[0.06]' : ''
                      } hover:bg-surface-700/40`}
                    >
                      <td
                        className="px-4 py-2 text-xs text-slate-400 whitespace-nowrap font-mono"
                        title={ev.event_timestamp}
                      >
                        {shortTime(ev.event_timestamp)}
                      </td>
                      <td className="px-4 py-2 text-xs font-mono text-slate-300">
                        {ev.event_type}
                      </td>
                      <td className="px-4 py-2 text-xs font-mono text-slate-400">
                        {ev.source_ip ?? '—'}
                      </td>
                      <td className="px-4 py-2 text-xs text-slate-300">
                        {ev.username ?? '—'}
                      </td>
                      <td className="px-4 py-2 text-xs text-slate-400">
                        {ev.hostname ?? '—'}
                      </td>
                      <td className="px-4 py-2">
                        <SeverityBadge severity={ev.severity} />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <p className="mt-3 text-xs text-slate-500">
        Need search, filters, or historical data?{' '}
        <Link to="/events" className="text-emerald-400 hover:underline">
          Open Event Explorer →
        </Link>
      </p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

/**
 * HH:MM:SS for compactness. For a live feed, the date is contextually
 * "today" — full absolute dates wrap in narrow columns. `title` attribute
 * on the cell carries the full ISO timestamp for hover precision.
 */
function shortTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleTimeString(undefined, {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

function isRecentEvent(iso: string): boolean {
  const t = new Date(iso).getTime();
  if (Number.isNaN(t)) return false;
  return Date.now() - t < RECENT_THRESHOLD_MS;
}

// ---------------------------------------------------------------------------
// Sub-components
// ---------------------------------------------------------------------------

function SourcesPill({
  online,
  total,
  loading,
  errored,
}: {
  online: number;
  total: number;
  loading: boolean;
  errored: boolean;
}) {
  if (loading) {
    return (
      <span className="text-xs text-slate-500">Loading sources…</span>
    );
  }
  if (errored) {
    return (
      <span className="text-xs text-slate-500">Sources unavailable</span>
    );
  }
  const healthy = total > 0 && online === total;
  const cls = healthy
    ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
    : 'bg-slate-500/15 text-slate-300 border-slate-500/30';
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded text-xs border ${cls}`}
    >
      <Server className="w-3.5 h-3.5" />
      {total === 0 ? 'No sources' : `${online}/${total} online`}
    </span>
  );
}

function StreamingIndicator({ active }: { active: boolean }) {
  if (!active) {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs text-slate-500">
        <span className="w-2 h-2 rounded-full bg-slate-500" />
        Idle
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-emerald-400">
      <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
      Streaming
    </span>
  );
}