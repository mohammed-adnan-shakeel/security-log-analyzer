import { useAuth } from '../context/AuthContext';
import { useOrg } from '../context/OrgContext';
import { useAsync } from '../hooks/useAsync';
import { listBatches } from '../services/ingestion';
import {
  formatAbsolute,
  formatNumber,
  formatRelative,
} from '../lib/format';
import {
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  Spinner,
} from '../components/ui';
import type {
  IngestionStatus,
  Organization,
  User,
} from '../types/api';

// ---------------------------------------------------------------------------
// Entry
// ---------------------------------------------------------------------------
export default function Settings() {
  const { user } = useAuth();
  const { selectedOrg, organizations } = useOrg();

  return (
    <div className="p-8 max-w-4xl">
      <header className="mb-6">
        <h1 className="text-2xl font-semibold text-slate-100">Settings</h1>
        <p className="text-sm text-slate-400 mt-1">
          Account, organization, and recent upload activity
        </p>
      </header>

      <AccountCard user={user} />
      <CurrentOrgCard org={selectedOrg} />
      <OrganizationsCard
        organizations={organizations}
        selectedOrgId={selectedOrg?.id ?? null}
      />
      {selectedOrg && <RecentUploadsCard orgId={selectedOrg.id} />}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Account
// ---------------------------------------------------------------------------
function AccountCard({ user }: { user: User | null }) {
  return (
    <Card className="mb-4">
      <CardHeader title="Account" />
      <div className="p-5">
        <dl className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
          <div>
            <dt className="text-slate-500">Name</dt>
            <dd className="text-slate-200 mt-0.5">{user?.full_name ?? '—'}</dd>
          </div>
          <div>
            <dt className="text-slate-500">Email</dt>
            <dd className="text-slate-200 mt-0.5">{user?.email ?? '—'}</dd>
          </div>
          <div>
            <dt className="text-slate-500">Status</dt>
            <dd className="text-slate-200 mt-0.5">
              {user?.is_active ? 'Active' : 'Inactive'}
            </dd>
          </div>
        </dl>
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Current organization
// ---------------------------------------------------------------------------
function CurrentOrgCard({ org }: { org: Organization | null }) {
  return (
    <Card className="mb-4">
      <CardHeader title="Current organization" />
      <div className="p-5">
        {org ? (
          <dl className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            <div>
              <dt className="text-slate-500">Name</dt>
              <dd className="text-slate-200 mt-0.5">{org.name}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Your role</dt>
              <dd className="text-slate-200 mt-0.5 capitalize">{org.role}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Organization ID</dt>
              <dd className="font-mono text-slate-400 mt-0.5 text-[11px] break-all">
                {org.id}
              </dd>
            </div>
            <div>
              <dt className="text-slate-500">Created</dt>
              <dd className="text-slate-200 mt-0.5">
                {formatAbsolute(org.created_at)}
              </dd>
            </div>
          </dl>
        ) : (
          <p className="text-xs text-slate-500">No organization selected.</p>
        )}
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// All organizations
// ---------------------------------------------------------------------------
function OrganizationsCard({
  organizations,
  selectedOrgId,
}: {
  organizations: Organization[];
  selectedOrgId: string | null;
}) {
  return (
    <Card className="mb-4">
      <CardHeader
        title={`Your organizations · ${organizations.length}`}
      />
      <div className="p-5">
        {organizations.length === 0 ? (
          <p className="text-xs text-slate-500">
            You are not a member of any organization yet.
          </p>
        ) : (
          <ul className="divide-y divide-surface-700">
            {organizations.map((o) => (
              <li
                key={o.id}
                className="py-2 flex items-center justify-between gap-3 text-xs"
              >
                <div className="min-w-0">
                  <div className="text-slate-200 truncate flex items-center gap-2">
                    {o.name}
                    {o.id === selectedOrgId && (
                      <span className="text-[10px] uppercase tracking-wider text-emerald-400">
                        current
                      </span>
                    )}
                  </div>
                  <div className="font-mono text-slate-500 text-[10px] mt-0.5 truncate">
                    {o.id}
                  </div>
                </div>
                <span className="text-slate-500 capitalize flex-shrink-0">
                  {o.role}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Recent uploads
// ---------------------------------------------------------------------------
const UPLOAD_ROWS = 10;

function RecentUploadsCard({ orgId }: { orgId: string }) {
  const { data, error, loading } = useAsync(
    () => listBatches(orgId),
    [orgId],
  );
  const batches = (data ?? []).slice(0, UPLOAD_ROWS);

  return (
    <Card>
      <CardHeader title="Recent uploads" />
      {error && <ErrorState message={error} />}
      {loading && !data ? (
        <Spinner />
      ) : batches.length === 0 ? (
        <EmptyState
          title="No uploads yet"
          description="Upload a log from the Event Explorer to see it here."
        />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-xs text-slate-500 uppercase tracking-wider border-b border-surface-700">
              <tr>
                <th className="text-left px-4 py-2 font-medium">File</th>
                <th className="text-left px-4 py-2 font-medium">When</th>
                <th className="text-left px-4 py-2 font-medium">Status</th>
                <th className="text-right px-4 py-2 font-medium">Accepted</th>
                <th className="text-right px-4 py-2 font-medium">Rejected</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-700">
              {batches.map((b) => (
                <tr key={b.id} className="hover:bg-surface-700/40">
                  <td
                    className="px-4 py-2 text-xs text-slate-300 font-mono truncate max-w-[16rem]"
                    title={b.filename ?? undefined}
                  >
                    {b.filename ?? '—'}
                  </td>
                  <td
                    className="px-4 py-2 text-xs text-slate-400 whitespace-nowrap"
                    title={formatAbsolute(b.received_at)}
                  >
                    {formatRelative(b.received_at)}
                  </td>
                  <td className="px-4 py-2">
                    <BatchStatusBadge status={b.status} />
                  </td>
                  <td className="px-4 py-2 text-right text-xs text-slate-300">
                    {formatNumber(b.accepted_count)}
                  </td>
                  <td className="px-4 py-2 text-right text-xs text-slate-400">
                    {formatNumber(b.rejected_count)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

const BATCH_STATUS_CLASSES: Record<IngestionStatus, string> = {
  completed: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  partial: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  failed: 'bg-red-500/15 text-red-300 border-red-500/30',
  processing: 'bg-slate-500/15 text-slate-300 border-slate-500/30',
};

function BatchStatusBadge({ status }: { status: IngestionStatus }) {
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium capitalize border ${BATCH_STATUS_CLASSES[status]}`}
    >
      {status}
    </span>
  );
}