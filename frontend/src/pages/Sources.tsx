import { Key, Plus, RefreshCw, Trash2 } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  Input,
  Spinner,
} from '../components/ui';
import { Modal } from '../components/Modal';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { useOrg } from '../context/OrgContext';
import { useToast } from '../context/ToastContext';
import { useAsync } from '../hooks/useAsync';
import {
  createSource,
  deleteSource,
  listCredentials,
  listSources,
  revokeCredential,
  rotateCredential,
} from '../services/sources';
import { formatAbsolute, formatRelative } from '../lib/format';
import type {
  CredentialMetadata,
  IssuedCredential,
  MonitoringSource,
  SourceStatus,
} from '../types/api';

const POLL_MS = 15_000;

// ---------------------------------------------------------------------------
// Entry
// ---------------------------------------------------------------------------
export default function Sources() {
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
          description="Create or select an organization from the sidebar to manage sources."
        />
      </div>
    );
  }
  return (
    <SourcesContent
      orgId={selectedOrg.id}
      isAdmin={selectedOrg.role === 'admin'}
    />
  );
}

// ---------------------------------------------------------------------------
// Data-driven content
// ---------------------------------------------------------------------------
function SourcesContent({
  orgId,
  isAdmin,
}: {
  orgId: string;
  isAdmin: boolean;
}) {
  const toast = useToast();
  const { data, error, refresh } = useAsync(
    () => listSources(orgId),
    [orgId],
    { pollMs: POLL_MS },
  );

  const [createOpen, setCreateOpen] = useState(false);
  const [issuedCredential, setIssuedCredential] =
    useState<IssuedCredential | null>(null);
  const [credentialsForSource, setCredentialsForSource] =
    useState<MonitoringSource | null>(null);
  const [pendingDelete, setPendingDelete] =
    useState<MonitoringSource | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const sources = data ?? [];
  const isInitialLoad = data === null;

  async function confirmDelete() {
    if (!pendingDelete) return;
    const source = pendingDelete;
    setPendingDelete(null);
    setDeletingId(source.id);
    try {
      await deleteSource(orgId, source.id);
      toast.success(`Source "${source.name}" deleted`);
      refresh();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Delete failed');
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div className="p-8 max-w-7xl">
      <header className="mb-6 flex items-end justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-2xl font-semibold text-slate-100">
            Monitoring Sources
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            {sources.length} registered source{sources.length === 1 ? '' : 's'}
            {!isAdmin && ' · read-only (analyst)'}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="ghost" onClick={refresh} disabled={isInitialLoad}>
            <RefreshCw
              className={`w-4 h-4 ${isInitialLoad ? 'animate-spin' : ''}`}
            />
            Refresh
          </Button>
          {isAdmin && (
            <Button onClick={() => setCreateOpen(true)}>
              <Plus className="w-4 h-4" />
              Register source
            </Button>
          )}
        </div>
      </header>

      {error && <ErrorState message={error} />}

      <Card>
        <CardHeader
          title={
            sources.length > 0
              ? `${sources.length} registered`
              : 'Registered sources'
          }
        />
        {isInitialLoad ? (
          <Spinner />
        ) : sources.length === 0 ? (
          <EmptyState
            title="No sources registered"
            description={
              isAdmin
                ? 'Register a source to start collecting events from a machine.'
                : 'Ask an organization admin to register a monitoring source.'
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-xs text-slate-500 uppercase tracking-wider border-b border-surface-700">
                <tr>
                  <th className="text-left px-4 py-2 font-medium">Name</th>
                  <th className="text-left px-4 py-2 font-medium">Hostname</th>
                  <th className="text-left px-4 py-2 font-medium">Status</th>
                  <th className="text-left px-4 py-2 font-medium">Agent</th>
                  <th className="text-left px-4 py-2 font-medium">
                    Last heartbeat
                  </th>
                  <th className="text-left px-4 py-2 font-medium">
                    Last event
                  </th>
                  <th className="text-right px-4 py-2 font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-surface-700">
                {sources.map((s) => (
                  <tr key={s.id} className="hover:bg-surface-700/40">
                    <td className="px-4 py-2 text-slate-200">{s.name}</td>
                    <td className="px-4 py-2 text-xs font-mono text-slate-400">
                      {s.hostname ?? '—'}
                    </td>
                    <td className="px-4 py-2">
                      <SourceStatusPill status={s.status} />
                    </td>
                    <td className="px-4 py-2 text-xs text-slate-400">
                      {s.agent_version ?? '—'}
                    </td>
                    <td
                      className="px-4 py-2 text-xs text-slate-400 whitespace-nowrap"
                      title={s.last_heartbeat ?? undefined}
                    >
                      {formatRelative(s.last_heartbeat)}
                    </td>
                    <td
                      className="px-4 py-2 text-xs text-slate-400 whitespace-nowrap"
                      title={s.last_event_at ?? undefined}
                    >
                      {formatRelative(s.last_event_at)}
                    </td>
                    <td className="px-4 py-2 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1">
                        <button
                          onClick={() => setCredentialsForSource(s)}
                          title="Manage credentials"
                          className="p-1.5 rounded text-slate-400 hover:text-slate-100 hover:bg-surface-700 transition-colors"
                        >
                          <Key className="w-3.5 h-3.5" />
                        </button>
                        {isAdmin && (
                          <button
                            onClick={() => setPendingDelete(s)}
                            disabled={deletingId === s.id}
                            title="Delete source"
                            className="p-1.5 rounded text-red-400 hover:text-red-300 hover:bg-red-500/10 transition-colors disabled:opacity-50"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {createOpen && (
        <CreateSourceModal
          orgId={orgId}
          onClose={() => setCreateOpen(false)}
          onCreated={(cred) => {
            setCreateOpen(false);
            setIssuedCredential(cred);
            toast.success('Source registered');
            refresh();
          }}
        />
      )}

      {issuedCredential && (
        <IssuedCredentialModal
          credential={issuedCredential}
          onAcknowledge={() => setIssuedCredential(null)}
        />
      )}

      {credentialsForSource && (
        <CredentialsModal
          orgId={orgId}
          source={credentialsForSource}
          isAdmin={isAdmin}
          onClose={() => setCredentialsForSource(null)}
          onRotated={(cred) => {
            setCredentialsForSource(null);
            setIssuedCredential(cred);
            toast.success('Credential rotated');
          }}
        />
      )}

      <ConfirmDialog
        open={pendingDelete !== null}
        title="Delete source"
        message={
          pendingDelete
            ? `Delete "${pendingDelete.name}"? This removes its credentials and cannot be undone. Any collector using this source will stop sending events immediately.`
            : ''
        }
        confirmLabel="Delete source"
        variant="danger"
        onConfirm={confirmDelete}
        onCancel={() => setPendingDelete(null)}
      />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Status pill
// ---------------------------------------------------------------------------
const STATUS_CONFIG: Record<SourceStatus, { label: string; cls: string }> = {
  online: {
    label: 'Online',
    cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  },
  offline: {
    label: 'Offline',
    cls: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  },
  never_connected: {
    label: 'Never connected',
    cls: 'bg-slate-500/15 text-slate-400 border-slate-500/30',
  },
};

function SourceStatusPill({ status }: { status: SourceStatus }) {
  const c = STATUS_CONFIG[status];
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium border ${c.cls}`}
    >
      {c.label}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Create source modal (unchanged behavior)
// ---------------------------------------------------------------------------
function CreateSourceModal({
  orgId,
  onClose,
  onCreated,
}: {
  orgId: string;
  onClose: () => void;
  onCreated: (credential: IssuedCredential) => void;
}) {
  const [name, setName] = useState('');
  const [hostname, setHostname] = useState('');
  const [platform, setPlatform] = useState('linux');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const res = await createSource(orgId, {
        name: name.trim(),
        hostname: hostname.trim() || undefined,
        platform: platform.trim() || undefined,
      });
      onCreated(res.initial_credential);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to create source');
      setSubmitting(false);
    }
  }

  return (
    <Modal open={true} title="Register monitoring source" onClose={onClose}>
      <form onSubmit={handleSubmit} className="space-y-3">
        <Input
          label="Name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="web-01"
          required
          maxLength={255}
          autoFocus
          hint="Unique per organization"
        />
        <Input
          label="Hostname (optional)"
          value={hostname}
          onChange={(e) => setHostname(e.target.value)}
          placeholder="web-01.internal"
          maxLength={255}
        />
        <Input
          label="Platform"
          value={platform}
          onChange={(e) => setPlatform(e.target.value)}
          placeholder="linux"
          maxLength={64}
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
            onClick={onClose}
            disabled={submitting}
          >
            Cancel
          </Button>
          <Button type="submit" disabled={!name.trim() || submitting}>
            {submitting ? 'Creating…' : 'Register source'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

// ---------------------------------------------------------------------------
// One-time credential display — non-dismissible (unchanged)
// ---------------------------------------------------------------------------
function IssuedCredentialModal({
  credential,
  onAcknowledge,
}: {
  credential: IssuedCredential;
  onAcknowledge: () => void;
}) {
  const [copied, setCopied] = useState(false);

  async function copyKey() {
    try {
      await navigator.clipboard.writeText(credential.key);
      setCopied(true);
      setTimeout(() => setCopied(false), 2_000);
    } catch {
      /* clipboard may be blocked */
    }
  }

  return (
    <Modal
      open={true}
      title="Collector credential"
      onClose={onAcknowledge}
      dismissible={false}
      maxWidth="max-w-lg"
    >
      <div className="space-y-4">
        <div className="text-xs text-amber-300 bg-amber-500/10 border border-amber-500/30 rounded px-3 py-2 leading-relaxed">
          This key is shown <strong>only once</strong>. Copy it now and store it
          securely. It cannot be recovered — you will need to rotate the
          credential if it is lost.
        </div>
        <div>
          <div className="text-xs text-slate-400 mb-1.5">Collector key</div>
          <div className="flex gap-2">
            <code className="flex-1 bg-surface-900 border border-surface-600 rounded px-3 py-2 text-xs text-slate-200 font-mono break-all select-all">
              {credential.key}
            </code>
            <Button type="button" variant="secondary" onClick={copyKey}>
              {copied ? 'Copied' : 'Copy'}
            </Button>
          </div>
        </div>
        <div className="text-xs text-slate-500 leading-relaxed">
          Add this to your collector's{' '}
          <code className="font-mono">config.yaml</code> as{' '}
          <code className="font-mono">collector_key</code>, then restart the
          collector.
        </div>
        <div className="flex justify-end pt-2">
          <Button type="button" onClick={onAcknowledge}>
            I've saved the key
          </Button>
        </div>
      </div>
    </Modal>
  );
}

// ---------------------------------------------------------------------------
// Credentials management modal — now uses ConfirmDialog for rotate/revoke
// ---------------------------------------------------------------------------
type PendingCredentialAction =
  | { kind: 'rotate' }
  | { kind: 'revoke'; credential: CredentialMetadata };

function CredentialsModal({
  orgId,
  source,
  isAdmin,
  onClose,
  onRotated,
}: {
  orgId: string;
  source: MonitoringSource;
  isAdmin: boolean;
  onClose: () => void;
  onRotated: (credential: IssuedCredential) => void;
}) {
  const toast = useToast();
  const { data, error, loading, refresh } = useAsync(
    () => listCredentials(orgId, source.id),
    [orgId, source.id],
  );

  const [actionError, setActionError] = useState<string | null>(null);
  const [rotating, setRotating] = useState(false);
  const [revokingId, setRevokingId] = useState<string | null>(null);
  const [pending, setPending] = useState<PendingCredentialAction | null>(null);

  async function confirmPending() {
    if (!pending) return;
    const action = pending;
    setPending(null);

    if (action.kind === 'rotate') {
      setRotating(true);
      setActionError(null);
      try {
        const cred = await rotateCredential(orgId, source.id);
        onRotated(cred);
      } catch (e) {
        setActionError(e instanceof Error ? e.message : 'Rotation failed');
        setRotating(false);
      }
      return;
    }

    // Revoke
    setRevokingId(action.credential.id);
    setActionError(null);
    try {
      await revokeCredential(orgId, source.id, action.credential.id);
      toast.success(`Credential ${action.credential.key_prefix}… revoked`);
      refresh();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : 'Revoke failed');
    } finally {
      setRevokingId(null);
    }
  }

  const confirmTitle =
    pending?.kind === 'rotate'
      ? 'Rotate credential'
      : pending?.kind === 'revoke'
        ? 'Revoke credential'
        : '';
  const confirmMessage =
    pending?.kind === 'rotate'
      ? `Rotate credential for "${source.name}"? All existing active credentials will be revoked immediately, and the collector must be reconfigured with the new key.`
      : pending?.kind === 'revoke'
        ? `Revoke credential "${pending.credential.key_prefix}…"? Any collector using it will stop sending events until reconfigured with a valid credential.`
        : '';
  const confirmLabel =
    pending?.kind === 'rotate'
      ? 'Rotate'
      : pending?.kind === 'revoke'
        ? 'Revoke'
        : 'Confirm';

  return (
    <>
      <Modal
        open={true}
        title={`Credentials · ${source.name}`}
        onClose={onClose}
        maxWidth="max-w-2xl"
      >
        <div className="space-y-4">
          {error && <ErrorState message={error} />}
          {actionError && <ErrorState message={actionError} />}

          {isAdmin && (
            <div className="flex items-center justify-between bg-surface-900 border border-surface-700 rounded px-3 py-2">
              <div className="text-xs text-slate-400">
                Rotating revokes all active credentials and issues a new one.
              </div>
              <Button
                variant="secondary"
                onClick={() => setPending({ kind: 'rotate' })}
                disabled={rotating}
              >
                <RefreshIcon spinning={rotating} />
                {rotating ? 'Rotating…' : 'Rotate'}
              </Button>
            </div>
          )}

          {loading && !data ? (
            <Spinner />
          ) : !data || data.length === 0 ? (
            <EmptyState
              title="No credentials"
              description="This source has no credential records."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-xs text-slate-500 uppercase tracking-wider border-b border-surface-700">
                  <tr>
                    <th className="text-left px-3 py-2 font-medium">Prefix</th>
                    <th className="text-left px-3 py-2 font-medium">Created</th>
                    <th className="text-left px-3 py-2 font-medium">Status</th>
                    {isAdmin && (
                      <th className="text-right px-3 py-2 font-medium">
                        Actions
                      </th>
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y divide-surface-700">
                  {data.map((cred) => {
                    const revoked = cred.revoked_at !== null;
                    return (
                      <tr key={cred.id}>
                        <td className="px-3 py-2 text-xs font-mono text-slate-300">
                          {cred.key_prefix}…
                        </td>
                        <td
                          className="px-3 py-2 text-xs text-slate-400 whitespace-nowrap"
                          title={formatAbsolute(cred.created_at)}
                        >
                          {formatRelative(cred.created_at)}
                        </td>
                        <td className="px-3 py-2">
                          {revoked ? (
                            <span
                              className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium bg-slate-500/15 text-slate-400 border border-slate-500/30"
                              title={cred.revoked_at ?? undefined}
                            >
                              Revoked {formatRelative(cred.revoked_at)}
                            </span>
                          ) : (
                            <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                              Active
                            </span>
                          )}
                        </td>
                        {isAdmin && (
                          <td className="px-3 py-2 text-right">
                            {!revoked && (
                              <button
                                onClick={() =>
                                  setPending({ kind: 'revoke', credential: cred })
                                }
                                disabled={revokingId === cred.id}
                                className="text-xs text-red-400 hover:text-red-300 disabled:opacity-50"
                              >
                                {revokingId === cred.id ? 'Revoking…' : 'Revoke'}
                              </button>
                            )}
                          </td>
                        )}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          <div className="flex justify-end pt-2">
            <Button variant="ghost" onClick={onClose}>
              Close
            </Button>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={pending !== null}
        title={confirmTitle}
        message={confirmMessage}
        confirmLabel={confirmLabel}
        variant="danger"
        onConfirm={confirmPending}
        onCancel={() => setPending(null)}
      />
    </>
  );
}

// Small local icon helper so the rotate button retains its spin behavior
// without re-importing `RotateCw` (already imported as `RefreshCw` above
// for the page-level refresh, so we reuse `RefreshCw` and animate it).
function RefreshIcon({ spinning }: { spinning: boolean }) {
  return (
    <RefreshCw
      className={`w-3.5 h-3.5 ${spinning ? 'animate-spin' : ''}`}
    />
  );
}