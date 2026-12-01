import { RefreshCw } from 'lucide-react';
import { useSearchParams, useLocation, useNavigate } from 'react-router-dom';
import {
  Button,
  Card,
  EmptyState,
  ErrorState,
  Input,
  Select,
  SeverityBadge,
  Spinner,
  StatusBadge,
} from '../components/ui';
import { useOrg } from '../context/OrgContext';
import { useAsync } from '../hooks/useAsync';
import { listAlerts } from '../services/alerts';
import { formatRelative, truncate } from '../lib/format';
import type { AlertStatus, Severity } from '../types/api';

const PAGE_SIZE = 50;
const POLL_MS = 15_000;

const SEVERITY_OPTIONS: Severity[] = [
  'critical',
  'high',
  'medium',
  'low',
  'info',
];
const STATUS_OPTIONS: AlertStatus[] = [
  'new',
  'acknowledged',
  'investigating',
  'resolved',
  'false_positive',
];

// ---------------------------------------------------------------------------
// Entry point
// ---------------------------------------------------------------------------
export default function Alerts() {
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
          description="Create or select an organization from the sidebar to view alerts."
        />
      </div>
    );
  }
  return <AlertsContent orgId={selectedOrg.id} />;
}

// ---------------------------------------------------------------------------
// Data-driven content
// ---------------------------------------------------------------------------
function AlertsContent({ orgId }: { orgId: string }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const location = useLocation();

  const statusFilter = (searchParams.get('status') ?? '') as AlertStatus | '';
  const severityFilter = (searchParams.get('severity') ?? '') as Severity | '';
  const sourceIpFilter = searchParams.get('source_ip') ?? '';
  const page = Math.max(0, parseInt(searchParams.get('page') ?? '0', 10) || 0);

  function updateParam(key: string, value: string) {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value);
    else next.delete(key);
    // Any filter change resets pagination. Pagination itself preserves filters.
    if (key !== 'page') next.delete('page');
    setSearchParams(next, { replace: true });
  }

  const { data, error, refresh } = useAsync(
    () =>
      listAlerts(orgId, {
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
        status: statusFilter || undefined,
        severity: severityFilter || undefined,
        source_ip: sourceIpFilter || undefined,
      }),
    [orgId, page, statusFilter, severityFilter, sourceIpFilter],
    { pollMs: POLL_MS },
  );

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const isInitialLoad = data === null;
  const hasFilters = Boolean(statusFilter || severityFilter || sourceIpFilter);

  function openAlert(alertId: string) {
    navigate(`/alerts/${alertId}`, {
      state: { from: location.pathname + location.search },
    });
  }

  return (
    <div className="p-8 max-w-7xl">
      <header className="mb-6 flex items-end justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-2xl font-semibold text-slate-100">Threat Alerts</h1>
          <p className="text-sm text-slate-400 mt-1">
            {total} alert{total === 1 ? '' : 's'}
            {hasFilters ? ' matching filters' : ''} · sorted by most recent
          </p>
        </div>
        <Button
          variant="ghost"
          onClick={refresh}
          disabled={isInitialLoad}
        >
          <RefreshCw
            className={`w-4 h-4 ${isInitialLoad ? 'animate-spin' : ''}`}
          />
          Refresh
        </Button>
      </header>

      <Card className="mb-4 p-4">
        <div className="flex flex-wrap items-end gap-3">
          <div className="w-48">
            <Select
              label="Status"
              value={statusFilter}
              onChange={(e) => updateParam('status', e.target.value)}
            >
              <option value="">All statuses</option>
              {STATUS_OPTIONS.map((s) => (
                <option key={s} value={s}>
                  {s.replace('_', ' ')}
                </option>
              ))}
            </Select>
          </div>
          <div className="w-44">
            <Select
              label="Severity"
              value={severityFilter}
              onChange={(e) => updateParam('severity', e.target.value)}
            >
              <option value="">All severities</option>
              {SEVERITY_OPTIONS.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </Select>
          </div>
          <div className="flex-1 min-w-[220px]">
            <Input
              label="Source IP"
              value={sourceIpFilter}
              onChange={(e) => updateParam('source_ip', e.target.value)}
              placeholder="Exact match"
            />
          </div>
          {hasFilters && (
            <Button
              variant="ghost"
              onClick={() => setSearchParams({}, { replace: true })}
            >
              Clear filters
            </Button>
          )}
        </div>
      </Card>

      {error && <ErrorState message={error} />}

      <Card>
        {isInitialLoad ? (
          <Spinner />
        ) : items.length === 0 ? (
          <EmptyState
            title={
              hasFilters
                ? 'No alerts match your filters'
                : 'No alerts detected yet'
            }
            description={
              hasFilters
                ? 'Try clearing or adjusting your filters.'
                : 'Alerts will appear here when detection rules match incoming events.'
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-xs text-slate-500 uppercase tracking-wider border-b border-surface-700">
                <tr>
                  <th className="text-left px-4 py-2 font-medium">Title</th>
                  <th className="text-left px-4 py-2 font-medium">Rule</th>
                  <th className="text-left px-4 py-2 font-medium">Source IP</th>
                  <th className="text-left px-4 py-2 font-medium">Account</th>
                  <th className="text-left px-4 py-2 font-medium">Severity</th>
                  <th className="text-left px-4 py-2 font-medium">Status</th>
                  <th className="text-right px-4 py-2 font-medium">Evidence</th>
                  <th className="text-left px-4 py-2 font-medium">When</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-surface-700">
                {items.map((a) => (
                  <tr
                    key={a.id}
                    onClick={() => openAlert(a.id)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        openAlert(a.id);
                      }
                    }}
                    tabIndex={0}
                    className="cursor-pointer hover:bg-surface-700/40 focus:bg-surface-700/40 focus:outline-none"
                  >
                    <td className="px-4 py-2 text-slate-200">
                      {truncate(a.title, 60)}
                    </td>
                    <td className="px-4 py-2 text-xs font-mono text-slate-400">
                      {a.rule_code}
                    </td>
                    <td className="px-4 py-2 text-xs font-mono text-slate-400">
                      {a.source_ip ?? '—'}
                    </td>
                    <td className="px-4 py-2 text-xs text-slate-300">
                      {a.username ?? '—'}
                    </td>
                    <td className="px-4 py-2">
                      <SeverityBadge severity={a.severity} />
                    </td>
                    <td className="px-4 py-2">
                      <StatusBadge status={a.status} />
                    </td>
                    <td className="px-4 py-2 text-right text-xs text-slate-400">
                      {a.event_count}
                    </td>
                    <td className="px-4 py-2 text-xs text-slate-400 whitespace-nowrap">
                      {formatRelative(a.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {!isInitialLoad && items.length > 0 && (
        <div className="mt-4 flex items-center justify-between text-xs text-slate-500">
          <div>
            Page {page + 1} of {totalPages}
          </div>
          <div className="flex gap-2">
            <Button
              variant="secondary"
              disabled={page === 0}
              onClick={() => updateParam('page', String(page - 1))}
            >
              Previous
            </Button>
            <Button
              variant="secondary"
              disabled={page + 1 >= totalPages}
              onClick={() => updateParam('page', String(page + 1))}
            >
              Next
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}