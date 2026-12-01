import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Plus,
  RefreshCw,
  Server,
  ShieldCheck,
  TrendingUp,
} from 'lucide-react';
import { useState, type FormEvent, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  Input,
  SeverityBadge,
  Spinner,
} from '../components/ui';
import { useOrg } from '../context/OrgContext';
import { useAsync } from '../hooks/useAsync';
import { fetchDashboard } from '../services/dashboard';
import { formatNumber, formatRelative, truncate } from '../lib/format';
import type { DashboardOverview, Severity } from '../types/api';

const SEVERITY_COLORS: Record<Severity, string> = {
  critical: '#dc2626',
  high: '#f59e0b',
  medium: '#eab308',
  low: '#3b82f6',
  info: '#64748b',
};

const TREND_LABEL_FORMATTER = new Intl.DateTimeFormat(undefined, {
  hour: '2-digit',
  minute: '2-digit',
});

// ---------------------------------------------------------------------------
// Entry point — decides which mode to render
// ---------------------------------------------------------------------------
export default function Overview() {
  const { selectedOrg, loading: orgLoading, createOrg } = useOrg();

  if (orgLoading) {
    return (
      <div className="h-full flex items-center justify-center">
        <Spinner />
      </div>
    );
  }
  if (!selectedOrg) {
    return <NoOrgView onCreate={createOrg} />;
  }
  return <DashboardContent orgId={selectedOrg.id} />;
}

// ---------------------------------------------------------------------------
// Empty-org onboarding — shown when the user has no organization yet.
// After creating one, OrgContext re-selects and this component is replaced
// by DashboardContent on the next render.
// ---------------------------------------------------------------------------
function NoOrgView({
  onCreate,
}: {
  onCreate: (name: string) => Promise<unknown>;
}) {
  const [name, setName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await onCreate(name.trim());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create organization');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="p-8 max-w-xl">
      <h1 className="text-2xl font-semibold text-slate-100">
        Welcome to Security Log Analyzer
      </h1>
      <p className="text-sm text-slate-400 mt-1 mb-6">
        Create your first organization to start monitoring security events.
      </p>
      <Card className="p-6">
        <form onSubmit={onSubmit} className="space-y-4">
          <Input
            label="Organization name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Acme Corp"
            maxLength={255}
            required
            autoFocus
          />
          {error && (
            <div className="text-xs text-red-300 bg-red-500/10 border border-red-500/30 rounded px-3 py-2">
              {error}
            </div>
          )}
          <Button type="submit" disabled={!name.trim() || submitting}>
            <Plus className="w-4 h-4" />
            {submitting ? 'Creating…' : 'Create organization'}
          </Button>
        </form>
      </Card>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Data-driven dashboard
// ---------------------------------------------------------------------------
function DashboardContent({ orgId }: { orgId: string }) {
  const { data, error, loading, refresh } = useAsync(
    () => fetchDashboard(orgId),
    [orgId],
    { pollMs: 30_000 },
  );

  // First load — nothing to show yet.
  if (loading && !data) {
    return (
      <div className="h-full flex items-center justify-center">
        <Spinner />
      </div>
    );
  }
  if (error) return <ErrorState message={error} />;
  if (!data) return null;

  return (
    <div className="p-8 max-w-7xl">
      <header className="mb-6 flex items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-100">Security Overview</h1>
          <p className="text-sm text-slate-400 mt-1">
            Live posture · refreshes every 30s
          </p>
        </div>
        <Button variant="ghost" onClick={refresh} disabled={loading}>
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          {loading ? 'Refreshing…' : 'Refresh'}
        </Button>
      </header>

      <StatRow data={data} />
      <ChartRow data={data} />
      <ListRow data={data} />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Stat cards
// ---------------------------------------------------------------------------
function StatRow({ data }: { data: DashboardOverview }) {
  const criticalHigh =
    data.alerts_by_severity.critical + data.alerts_by_severity.high;
  const sourcesHealthy =
    data.sources_total > 0 && data.sources_online === data.sources_total;

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
      <StatCard
        label="Total events"
        value={formatNumber(data.total_events)}
        sub={`${formatNumber(data.events_last_24h)} in last 24h`}
        icon={<Activity className="w-5 h-5" />}
        accent="text-emerald-400"
      />
      <StatCard
        label="Open alerts"
        value={formatNumber(data.open_alerts)}
        sub={`${formatNumber(data.total_alerts)} total`}
        icon={<AlertTriangle className="w-5 h-5" />}
        accent={data.open_alerts > 0 ? 'text-amber-400' : 'text-slate-400'}
      />
      <StatCard
        label="Critical + High"
        value={formatNumber(criticalHigh)}
        sub={criticalHigh > 0 ? 'Needs review' : 'None outstanding'}
        icon={<ShieldCheck className="w-5 h-5" />}
        accent={criticalHigh > 0 ? 'text-red-400' : 'text-slate-400'}
      />
      <StatCard
        label="Sources online"
        value={`${data.sources_online} / ${data.sources_total}`}
        sub={
          data.sources_total === 0
            ? 'None registered'
            : sourcesHealthy
              ? 'All healthy'
              : 'Some offline'
        }
        icon={<Server className="w-5 h-5" />}
        accent={sourcesHealthy ? 'text-emerald-400' : 'text-slate-400'}
      />
    </div>
  );
}

function StatCard({
  label,
  value,
  sub,
  icon,
  accent,
}: {
  label: string;
  value: string;
  sub: string;
  icon: ReactNode;
  accent: string;
}) {
  return (
    <Card className="p-5">
      <div className="flex items-start justify-between">
        <div className={accent}>{icon}</div>
        <TrendingUp className="w-3.5 h-3.5 text-slate-600" />
      </div>
      <div className="mt-3">
        <div className="text-2xl font-semibold text-slate-100">{value}</div>
        <div className="text-xs text-slate-400 mt-0.5">{label}</div>
        <div className="text-[11px] text-slate-500 mt-1">{sub}</div>
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Charts
// ---------------------------------------------------------------------------
const TOOLTIP_STYLE = {
  background: '#1a2233',
  border: '1px solid #374151',
  borderRadius: 6,
  fontSize: 12,
} as const;

function ChartRow({ data }: { data: DashboardOverview }) {
  const trend = data.event_trend.map((b) => ({
    label: TREND_LABEL_FORMATTER.format(new Date(b.bucket)),
    count: b.count,
  }));
  const severity = (
    ['critical', 'high', 'medium', 'low', 'info'] as Severity[]
  ).map((s) => ({ severity: s, count: data.alerts_by_severity[s] ?? 0 }));

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 mb-6">
      <Card className="lg:col-span-2">
        <CardHeader title="Event volume · last 24h" />
        <div className="p-4 h-64">
          {trend.length === 0 ? (
            <EmptyState
              title="No events in the last 24h"
              description="Upload logs or connect a collector to start monitoring."
            />
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trend}>
                <defs>
                  <linearGradient id="trendFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#10b981" stopOpacity={0.35} />
                    <stop offset="100%" stopColor="#10b981" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="#1f2937" strokeDasharray="3 3" />
                <XAxis
                  dataKey="label"
                  stroke="#64748b"
                  fontSize={11}
                  interval="preserveStartEnd"
                />
                <YAxis
                  stroke="#64748b"
                  fontSize={11}
                  allowDecimals={false}
                />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Area
                  type="monotone"
                  dataKey="count"
                  stroke="#10b981"
                  fill="url(#trendFill)"
                  strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          )}
        </div>
      </Card>

      <Card>
        <CardHeader title="Alerts by severity" />
        <div className="p-4 h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={severity}>
              <CartesianGrid stroke="#1f2937" strokeDasharray="3 3" />
              <XAxis dataKey="severity" stroke="#64748b" fontSize={11} />
              <YAxis stroke="#64748b" fontSize={11} allowDecimals={false} />
              <Tooltip contentStyle={TOOLTIP_STYLE} />
              <Bar dataKey="count">
                {severity.map((entry) => (
                  <Cell
                    key={entry.severity}
                    fill={SEVERITY_COLORS[entry.severity]}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Lists
// ---------------------------------------------------------------------------
function ListRow({ data }: { data: DashboardOverview }) {
  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <Card>
        <CardHeader title="Top suspicious source IPs · last 24h" />
        {data.top_source_ips.length === 0 ? (
          <EmptyState title="No source IPs in the last 24h" />
        ) : (
          <ul className="divide-y divide-surface-700">
            {data.top_source_ips.map((row) => (
              <li
                key={row.ip}
                className="px-5 py-2.5 flex items-center justify-between text-sm"
              >
                <Link
                  to={`/events?ip=${encodeURIComponent(row.ip)}`}
                  className="font-mono text-slate-300 hover:text-emerald-300"
                >
                  {row.ip}
                </Link>
                <span className="text-slate-500">
                  {formatNumber(row.count)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card>
        <CardHeader
          title="Recent alerts"
          action={
            <Link
              to="/alerts"
              className="text-xs text-emerald-400 hover:underline flex items-center gap-1"
            >
              View all <ArrowRight className="w-3 h-3" />
            </Link>
          }
        />
        {data.recent_alerts.length === 0 ? (
          <EmptyState title="No alerts detected yet" />
        ) : (
          <ul className="divide-y divide-surface-700">
            {data.recent_alerts.map((a) => (
              <li key={a.id}>
                <Link
                  to={`/alerts/${a.id}`}
                  className="block px-5 py-3 hover:bg-surface-700/40"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="text-sm text-slate-200 truncate">
                        {truncate(a.title, 60)}
                      </div>
                      <div className="text-[11px] text-slate-500 mt-0.5">
                        {a.rule_code} · {formatRelative(a.created_at)}
                      </div>
                    </div>
                    <SeverityBadge severity={a.severity} />
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}