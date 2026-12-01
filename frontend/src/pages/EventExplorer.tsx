import { RefreshCw, Upload } from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Button,
  Card,
  EmptyState,
  ErrorState,
  Input,
  Select,
  SeverityBadge,
  Spinner,
} from '../components/ui';
import { Modal } from '../components/Modal';
import { useOrg } from '../context/OrgContext';
import { useAsync } from '../hooks/useAsync';
import { listEvents } from '../services/events';
import { uploadLog, type UploadFormat } from '../services/ingestion';
import { formatAbsolute, truncate } from '../lib/format';
import type {
  EventType,
  SecurityEvent,
  Severity,
  UploadResponse,
} from '../types/api';

const PAGE_SIZE = 50;

const EVENT_TYPE_OPTIONS: EventType[] = [
  'authentication_success',
  'authentication_failure',
  'authentication_failure_invalid_user',
  'privilege_change',
  'authorization_failure',
  'session_started',
  'session_ended',
  'informational',
  'unknown',
];

const SEVERITY_OPTIONS: Severity[] = [
  'critical',
  'high',
  'medium',
  'low',
  'info',
];

// ---------------------------------------------------------------------------
// Entry point
// ---------------------------------------------------------------------------
export default function EventExplorer() {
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
          description="Create or select an organization from the sidebar to browse events."
        />
      </div>
    );
  }
  return <EventExplorerContent orgId={selectedOrg.id} />;
}

// ---------------------------------------------------------------------------
// Data-driven content
// ---------------------------------------------------------------------------
function EventExplorerContent({ orgId }: { orgId: string }) {
  const [searchParams, setSearchParams] = useSearchParams();

  // URL-backed filter state. `ip` is accepted as an alias for `source_ip`
  // because AlertDetails (6.5) links to `/events?ip=X`.
  const eventTypeFilter = (searchParams.get('event_type') ?? '') as EventType | '';
  const severityFilter = (searchParams.get('severity') ?? '') as Severity | '';
  const sourceIpFilter =
    searchParams.get('source_ip') ?? searchParams.get('ip') ?? '';
  const usernameFilter = searchParams.get('username') ?? '';
  const sinceFilter = searchParams.get('since') ?? '';
  const untilFilter = searchParams.get('until') ?? '';
  const page = Math.max(0, parseInt(searchParams.get('page') ?? '0', 10) || 0);

  function updateParam(key: string, value: string) {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value);
    else next.delete(key);
    // Normalize the `ip` alias to `source_ip` on first write.
    if (key === 'source_ip') next.delete('ip');
    if (key !== 'page') next.delete('page');
    setSearchParams(next, { replace: true });
  }

  function clearFilters() {
    setSearchParams({}, { replace: true });
  }

  const { data, error, loading, refresh } = useAsync(
    () =>
      listEvents(orgId, {
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
        event_type: eventTypeFilter || undefined,
        severity: severityFilter || undefined,
        source_ip: sourceIpFilter || undefined,
        username: usernameFilter || undefined,
        since: sinceFilter || undefined,
        until: untilFilter || undefined,
      }),
    [
      orgId,
      page,
      eventTypeFilter,
      severityFilter,
      sourceIpFilter,
      usernameFilter,
      sinceFilter,
      untilFilter,
    ],
  );

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const isInitialLoad = data === null;
  const hasFilters = Boolean(
    eventTypeFilter ||
      severityFilter ||
      sourceIpFilter ||
      usernameFilter ||
      sinceFilter ||
      untilFilter,
  );

  // Reset page if filters reduced total pages below current page.
  // Rare — only after a filter change while user is deep in the list.
  useEffect(() => {
    if (!data || page === 0) return;
    if (data.items.length === 0 && data.total > 0) {
      const next = new URLSearchParams(searchParams);
      next.delete('page');
      setSearchParams(next, { replace: true });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, page]);

  // Modal state
  const [uploadOpen, setUploadOpen] = useState(false);
  const [selectedEvent, setSelectedEvent] = useState<SecurityEvent | null>(
    null,
  );

  return (
    <div className="p-8 max-w-7xl">
      <header className="mb-6 flex items-end justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-2xl font-semibold text-slate-100">
            Event Explorer
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            {total} event{total === 1 ? '' : 's'}
            {hasFilters ? ' matching filters' : ''} · newest first
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="ghost" onClick={refresh} disabled={loading}>
            <RefreshCw
              className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`}
            />
            Refresh
          </Button>
          <Button onClick={() => setUploadOpen(true)}>
            <Upload className="w-4 h-4" />
            Upload log
          </Button>
        </div>
      </header>

      <FiltersCard
        eventTypeFilter={eventTypeFilter}
        severityFilter={severityFilter}
        sourceIpFilter={sourceIpFilter}
        usernameFilter={usernameFilter}
        sinceFilter={sinceFilter}
        untilFilter={untilFilter}
        hasFilters={hasFilters}
        onUpdate={updateParam}
        onClear={clearFilters}
      />

      {error && <ErrorState message={error} />}

      <Card>
        {isInitialLoad ? (
          <Spinner />
        ) : items.length === 0 ? (
          <EmptyState
            title={
              hasFilters ? 'No events match your filters' : 'No events yet'
            }
            description={
              hasFilters
                ? 'Try clearing or adjusting your filters.'
                : 'Upload a log or connect a collector to see events here.'
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-xs text-slate-500 uppercase tracking-wider border-b border-surface-700">
                <tr>
                  <th className="text-left px-4 py-2 font-medium">Time</th>
                  <th className="text-left px-4 py-2 font-medium">Type</th>
                  <th className="text-left px-4 py-2 font-medium">Severity</th>
                  <th className="text-left px-4 py-2 font-medium">Source IP</th>
                  <th className="text-left px-4 py-2 font-medium">User</th>
                  <th className="text-left px-4 py-2 font-medium">Host</th>
                  <th className="text-left px-4 py-2 font-medium">Message</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-surface-700">
                {items.map((ev) => (
                  <tr
                    key={ev.id}
                    onClick={() => setSelectedEvent(ev)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        setSelectedEvent(ev);
                      }
                    }}
                    tabIndex={0}
                    className="cursor-pointer hover:bg-surface-700/40 focus:bg-surface-700/40 focus:outline-none"
                  >
                    <td
                      className="px-4 py-2 text-xs text-slate-400 whitespace-nowrap"
                      title={ev.event_timestamp}
                    >
                      {formatAbsolute(ev.event_timestamp)}
                    </td>
                    <td className="px-4 py-2 text-xs font-mono text-slate-300">
                      {ev.event_type}
                    </td>
                    <td className="px-4 py-2">
                      <SeverityBadge severity={ev.severity} />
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
                    <td className="px-4 py-2 text-xs text-slate-400 max-w-md">
                      {truncate(ev.message, 80)}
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

      <UploadModal
        open={uploadOpen}
        orgId={orgId}
        onClose={() => setUploadOpen(false)}
        onUploaded={refresh}
      />

      {selectedEvent && (
        <EventDetailModal
          event={selectedEvent}
          onClose={() => setSelectedEvent(null)}
          onFilterByIp={(ip) => {
            setSelectedEvent(null);
            updateParam('source_ip', ip);
          }}
          onFilterByUser={(user) => {
            setSelectedEvent(null);
            updateParam('username', user);
          }}
        />
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Filters
// ---------------------------------------------------------------------------
function FiltersCard({
  eventTypeFilter,
  severityFilter,
  sourceIpFilter,
  usernameFilter,
  sinceFilter,
  untilFilter,
  hasFilters,
  onUpdate,
  onClear,
}: {
  eventTypeFilter: EventType | '';
  severityFilter: Severity | '';
  sourceIpFilter: string;
  usernameFilter: string;
  sinceFilter: string;
  untilFilter: string;
  hasFilters: boolean;
  onUpdate: (key: string, value: string) => void;
  onClear: () => void;
}) {
  return (
    <Card className="mb-4 p-4">
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
        <Select
          label="Event type"
          value={eventTypeFilter}
          onChange={(e) => onUpdate('event_type', e.target.value)}
        >
          <option value="">All types</option>
          {EVENT_TYPE_OPTIONS.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </Select>
        <Select
          label="Severity"
          value={severityFilter}
          onChange={(e) => onUpdate('severity', e.target.value)}
        >
          <option value="">All severities</option>
          {SEVERITY_OPTIONS.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </Select>
        <Input
          label="Source IP"
          value={sourceIpFilter}
          onChange={(e) => onUpdate('source_ip', e.target.value)}
          placeholder="Exact match"
        />
        <Input
          label="Username"
          value={usernameFilter}
          onChange={(e) => onUpdate('username', e.target.value)}
          placeholder="Exact match"
        />
        <label className="block">
          <span className="block text-xs font-medium text-slate-400 mb-1.5">
            Since
          </span>
          <input
            type="datetime-local"
            value={isoToLocalInput(sinceFilter)}
            onChange={(e) => onUpdate('since', localInputToIso(e.target.value))}
            className="w-full bg-surface-900 border border-surface-600 rounded-md px-3 py-2 text-sm text-slate-100 focus:outline-none focus:border-emerald-500/60"
          />
        </label>
        <label className="block">
          <span className="block text-xs font-medium text-slate-400 mb-1.5">
            Until
          </span>
          <input
            type="datetime-local"
            value={isoToLocalInput(untilFilter)}
            onChange={(e) => onUpdate('until', localInputToIso(e.target.value))}
            className="w-full bg-surface-900 border border-surface-600 rounded-md px-3 py-2 text-sm text-slate-100 focus:outline-none focus:border-emerald-500/60"
          />
        </label>
        {hasFilters && (
          <div className="flex items-end">
            <Button variant="ghost" onClick={onClear}>
              Clear filters
            </Button>
          </div>
        )}
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Upload modal
// ---------------------------------------------------------------------------
function UploadModal({
  open,
  orgId,
  onClose,
  onUploaded,
}: {
  open: boolean;
  orgId: string;
  onClose: () => void;
  onUploaded: () => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [format, setFormat] = useState<UploadFormat>('auto');
  const [hostname, setHostname] = useState('');
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState<UploadResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  function reset() {
    setFile(null);
    setFormat('auto');
    setHostname('');
    setUploading(false);
    setResult(null);
    setError(null);
  }

  function handleClose() {
    if (uploading) return;
    reset();
    onClose();
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    setError(null);
    setResult(null);
    try {
      const res = await uploadLog(orgId, file, format, hostname || undefined);
      setResult(res);
      onUploaded();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Upload failed');
    } finally {
      setUploading(false);
    }
  }

  return (
    <Modal open={open} title="Upload log file" onClose={handleClose}>
      {result ? (
        <UploadSuccess result={result} onClose={handleClose} />
      ) : (
        <form onSubmit={handleSubmit} className="space-y-3">
          <label className="block">
            <span className="block text-xs font-medium text-slate-400 mb-1.5">
              File
            </span>
            <input
              type="file"
              accept=".log,.txt,.json,.ndjson,.csv"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="block w-full text-xs text-slate-300 file:mr-3 file:py-1.5 file:px-3 file:rounded file:border-0 file:bg-surface-700 file:text-slate-200 hover:file:bg-surface-600"
            />
          </label>

          <Select
            label="Format"
            value={format}
            onChange={(e) => setFormat(e.target.value as UploadFormat)}
          >
            <option value="auto">Auto-detect</option>
            <option value="linux_auth">Linux auth.log</option>
            <option value="json">JSON</option>
            <option value="csv">CSV</option>
          </Select>

          <Input
            label="Source hostname (optional)"
            value={hostname}
            onChange={(e) => setHostname(e.target.value)}
            placeholder="srv-01"
            maxLength={255}
          />

          {error && (
            <div className="text-xs text-red-300 bg-red-500/10 border border-red-500/30 rounded px-3 py-2">
              {error}
            </div>
          )}

          <div className="flex justify-end gap-2 pt-1">
            <Button
              type="button"
              variant="ghost"
              onClick={handleClose}
              disabled={uploading}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={!file || uploading}>
              {uploading ? 'Uploading…' : 'Upload'}
            </Button>
          </div>
        </form>
      )}
    </Modal>
  );
}

function UploadSuccess({
  result,
  onClose,
}: {
  result: UploadResponse;
  onClose: () => void;
}) {
  const { batch, error_sample } = result;
  return (
    <div className="space-y-3">
      <div className="text-xs text-emerald-300 bg-emerald-500/10 border border-emerald-500/30 rounded px-3 py-2">
        Upload processed. Accepted <strong>{batch.accepted_count}</strong> event
        {batch.accepted_count === 1 ? '' : 's'}
        {batch.rejected_count > 0 && (
          <>
            {' '}
            · {batch.rejected_count} rejected
          </>
        )}
        .
      </div>
      <dl className="grid grid-cols-2 gap-2 text-xs">
        <div>
          <dt className="text-slate-500">Format</dt>
          <dd className="text-slate-200 font-mono mt-0.5">
            {batch.kind} · status: {batch.status}
          </dd>
        </div>
        <div>
          <dt className="text-slate-500">Total rows</dt>
          <dd className="text-slate-200 mt-0.5">{batch.received_count}</dd>
        </div>
      </dl>
      {error_sample.length > 0 && (
        <details className="text-xs text-slate-500">
          <summary className="cursor-pointer hover:text-slate-300">
            First {error_sample.length} error
            {error_sample.length === 1 ? '' : 's'}
          </summary>
          <ul className="mt-1.5 space-y-1 font-mono text-[11px] text-amber-300/80 max-h-40 overflow-y-auto">
            {error_sample.map((err, i) => (
              <li key={i} className="break-all">
                {err}
              </li>
            ))}
          </ul>
        </details>
      )}
      <div className="flex justify-end pt-1">
        <Button onClick={onClose}>Done</Button>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Event detail modal
// ---------------------------------------------------------------------------
function EventDetailModal({
  event,
  onClose,
  onFilterByIp,
  onFilterByUser,
}: {
  event: SecurityEvent;
  onClose: () => void;
  onFilterByIp: (ip: string) => void;
  onFilterByUser: (user: string) => void;
}) {
  const hasNormalizedData =
    event.normalized_data && Object.keys(event.normalized_data).length > 0;

  return (
    <Modal open={true} title="Event details" onClose={onClose} maxWidth="max-w-3xl">
      <div className="space-y-4">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-sm font-mono text-slate-200">
            {event.event_type}
          </span>
          <SeverityBadge severity={event.severity} />
        </div>

        <dl className="grid grid-cols-1 md:grid-cols-2 gap-x-6 gap-y-2 text-xs">
          <div>
            <dt className="text-slate-500">Event UID</dt>
            <dd className="font-mono text-slate-300 mt-0.5 break-all text-[11px]">
              {event.event_uid}
            </dd>
          </div>
          <div>
            <dt className="text-slate-500">Event time</dt>
            <dd className="text-slate-300 mt-0.5">
              {formatAbsolute(event.event_timestamp)}
            </dd>
          </div>
          <div>
            <dt className="text-slate-500">Received</dt>
            <dd className="text-slate-300 mt-0.5">
              {formatAbsolute(event.received_at)}
            </dd>
          </div>
          <div>
            <dt className="text-slate-500">Service</dt>
            <dd className="text-slate-300 mt-0.5">{event.service ?? '—'}</dd>
          </div>
          <div>
            <dt className="text-slate-500">Source IP</dt>
            <dd className="font-mono text-slate-300 mt-0.5 flex items-center gap-2">
              {event.source_ip ?? '—'}
              {event.source_ip && (
                <button
                  type="button"
                  onClick={() => onFilterByIp(event.source_ip!)}
                  className="text-emerald-400 hover:underline text-[10px] uppercase tracking-wider"
                >
                  Filter
                </button>
              )}
            </dd>
          </div>
          <div>
            <dt className="text-slate-500">Destination IP</dt>
            <dd className="font-mono text-slate-300 mt-0.5">
              {event.destination_ip ?? '—'}
            </dd>
          </div>
          <div>
            <dt className="text-slate-500">Username</dt>
            <dd className="text-slate-300 mt-0.5 flex items-center gap-2">
              {event.username ?? '—'}
              {event.username && (
                <button
                  type="button"
                  onClick={() => onFilterByUser(event.username!)}
                  className="text-emerald-400 hover:underline text-[10px] uppercase tracking-wider"
                >
                  Filter
                </button>
              )}
            </dd>
          </div>
          <div>
            <dt className="text-slate-500">Hostname</dt>
            <dd className="text-slate-300 mt-0.5">{event.hostname ?? '—'}</dd>
          </div>
        </dl>

        {event.message && (
          <div>
            <div className="text-xs text-slate-500 mb-1">Message</div>
            <pre className="bg-surface-900 border border-surface-700 rounded p-3 text-xs text-slate-300 font-mono whitespace-pre-wrap break-all">
              {event.message}
            </pre>
          </div>
        )}

        {hasNormalizedData && (
          <div>
            <div className="text-xs text-slate-500 mb-1">
              Normalized data
            </div>
            <pre className="bg-surface-900 border border-surface-700 rounded p-3 text-xs text-slate-300 font-mono whitespace-pre-wrap overflow-x-auto max-h-64 overflow-y-auto">
              {JSON.stringify(event.normalized_data, null, 2)}
            </pre>
          </div>
        )}
      </div>
    </Modal>
  );
}

// ---------------------------------------------------------------------------
// Date helpers — convert between <input type="datetime-local"> (local-time
// format "YYYY-MM-DDTHH:MM", no offset) and UTC ISO strings (backend format).
// ---------------------------------------------------------------------------
function localInputToIso(value: string): string {
  if (!value) return '';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return '';
  return d.toISOString();
}

function isoToLocalInput(iso: string | null): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  // Shift by local timezone offset, then slice off the "Z" and seconds.
  const offsetMs = d.getTimezoneOffset() * 60_000;
  const local = new Date(d.getTime() - offsetMs);
  return local.toISOString().slice(0, 16);
}