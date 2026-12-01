import { RefreshCw } from 'lucide-react';
import { useState } from 'react';
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  Input,
  Select,
  SeverityBadge,
  Spinner,
} from '../components/ui';
import { useOrg } from '../context/OrgContext';
import { useAsync } from '../hooks/useAsync';
import { listRules, updateRule } from '../services/rules';
import { formatDuration } from '../lib/format';
import type { DetectionRule, Severity } from '../types/api';
import { useToast } from '../context/ToastContext';

const SEVERITY_OPTIONS: Severity[] = ['low', 'medium', 'high', 'critical'];

// ---------------------------------------------------------------------------
// Entry point
// ---------------------------------------------------------------------------
export default function DetectionRules() {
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
          description="Create or select an organization from the sidebar to view detection rules."
        />
      </div>
    );
  }
  return (
    <DetectionRulesContent
      orgId={selectedOrg.id}
      isAdmin={selectedOrg.role === 'admin'}
    />
  );
}

// ---------------------------------------------------------------------------
// Data-driven content
// ---------------------------------------------------------------------------
function DetectionRulesContent({
  orgId,
  isAdmin,
}: {
  orgId: string;
  isAdmin: boolean;
}) {
  const { data, error, refresh } = useAsync(
    () => listRules(orgId),
    [orgId],
  );

  const rules = data ?? [];
  const isInitialLoad = data === null;

  return (
    <div className="p-8 max-w-5xl">
      <header className="mb-6 flex items-end justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-2xl font-semibold text-slate-100">
            Detection Rules
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            {rules.length} rule{rules.length === 1 ? '' : 's'} configured
            {!isAdmin && ' · read-only (analyst)'}
          </p>
        </div>
        <Button variant="ghost" onClick={refresh} disabled={isInitialLoad}>
          <RefreshCw
            className={`w-4 h-4 ${isInitialLoad ? 'animate-spin' : ''}`}
          />
          Refresh
        </Button>
      </header>

      {error && <ErrorState message={error} />}

      {isInitialLoad ? (
        <Spinner />
      ) : rules.length === 0 ? (
        <EmptyState
          title="No detection rules configured"
          description="Rules are seeded automatically when an organization is created."
        />
      ) : (
        <div className="space-y-3">
          {rules.map((rule) => (
            <RuleCard
              key={rule.id}
              rule={rule}
              orgId={orgId}
              isAdmin={isAdmin}
              onChanged={refresh}
            />
          ))}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Rule card — list view and inline edit view
// ---------------------------------------------------------------------------
function RuleCard({
  rule,
  orgId,
  isAdmin,
  onChanged,
}: {
  rule: DetectionRule;
  orgId: string;
  isAdmin: boolean;
  onChanged: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [threshold, setThreshold] = useState(rule.threshold);
  const [window, setWindow] = useState(rule.time_window_seconds);
  const [severity, setSeverity] = useState<Severity>(rule.severity);
  const [toggling, setToggling] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toast = useToast();

  function startEditing() {
    // Reset form to the rule's current values whenever entering edit mode —
    // protects against stale values from a prior cancelled edit.
    setThreshold(rule.threshold);
    setWindow(rule.time_window_seconds);
    setSeverity(rule.severity);
    setError(null);
    setEditing(true);
  }

  function cancelEditing() {
    setEditing(false);
    setError(null);
  }

  async function toggleEnabled() {
    if (editing) return;
    setError(null);
    setToggling(true);
    try {
      await updateRule(orgId, rule.id, { enabled: !rule.enabled });
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Update failed');
    } finally {
      setToggling(false);
    }
  }

  async function save() {
    // Match backend bounds — avoid a 422 round-trip for obvious typos.
    if (!Number.isInteger(threshold) || threshold < 1 || threshold > 1000) {
    setError('Threshold must be an integer between 1 and 1000');
    return;
  }

  if (!Number.isInteger(window) || window < 30 || window > 86400) {
    setError('Time window must be between 30 and 86400 seconds');
    return;
  }

  setSaving(true);
  setError(null);

  try {
    await updateRule(orgId, rule.id, {
      threshold,
      time_window_seconds: window,
      severity,
    });

    toast.success('Rule configuration saved');
    setEditing(false);
    onChanged();
  } catch (e) {
    setError(e instanceof Error ? e.message : 'Update failed');
  } finally {
    setSaving(false);
  }
}

  return (
    <Card>
      <CardHeader
        title={rule.name}
        action={
          <div className="flex items-center gap-3">
            {!rule.enabled && (
              <span className="text-[11px] font-medium text-slate-500">
                Disabled
              </span>
            )}
            {isAdmin ? (
              <button
                onClick={toggleEnabled}
                disabled={toggling || editing}
                role="switch"
                aria-checked={rule.enabled}
                aria-label={rule.enabled ? 'Disable rule' : 'Enable rule'}
                title={
                  editing
                    ? 'Finish editing before toggling'
                    : rule.enabled
                      ? 'Disable rule'
                      : 'Enable rule'
                }
                className={`relative w-9 h-5 rounded-full transition-colors disabled:opacity-50 disabled:cursor-not-allowed ${
                  rule.enabled ? 'bg-emerald-500' : 'bg-surface-600'
                }`}
              >
                <span
                  className={`absolute top-0.5 w-4 h-4 rounded-full bg-white transition-transform ${
                    rule.enabled ? 'translate-x-4' : 'translate-x-0.5'
                  }`}
                />
              </button>
            ) : (
              <span
                className={`text-[11px] font-medium ${
                  rule.enabled ? 'text-emerald-400' : 'text-slate-500'
                }`}
              >
                {rule.enabled ? 'Enabled' : 'Disabled'}
              </span>
            )}
          </div>
        }
      />

      <div className="p-5">
        <div className="flex items-center gap-2 mb-2 flex-wrap">
          <code className="text-xs text-slate-500 font-mono">
            {rule.rule_code}
          </code>
          {rule.attack_technique && (
            <span className="text-[11px] text-slate-400 bg-surface-700 border border-surface-600 rounded px-1.5 py-0.5">
              MITRE {rule.attack_technique}
            </span>
          )}
          <SeverityBadge severity={rule.severity} />
        </div>

        {rule.description && (
          <p className="text-xs text-slate-400 leading-relaxed">
            {rule.description}
          </p>
        )}

        {!editing ? (
          <div className="mt-4 grid grid-cols-3 gap-4 text-xs">
            <div>
              <div className="text-slate-500">Threshold</div>
              <div className="text-slate-200 mt-0.5">{rule.threshold}</div>
            </div>
            <div>
              <div className="text-slate-500">Time window</div>
              <div className="text-slate-200 mt-0.5">
                {formatDuration(rule.time_window_seconds)}
              </div>
            </div>
            <div>
              <div className="text-slate-500">Severity</div>
              <div className="text-slate-200 mt-0.5 capitalize">
                {rule.severity}
              </div>
            </div>
          </div>
        ) : (
          <div className="mt-4 grid grid-cols-1 md:grid-cols-3 gap-3">
            <Input
              label="Threshold"
              type="number"
              min={1}
              max={1000}
              value={threshold}
              onChange={(e) => setThreshold(parseInt(e.target.value, 10) || 0)}
              disabled={saving}
              hint="1 – 1000 occurrences"
            />
            <Input
              label="Time window (seconds)"
              type="number"
              min={30}
              max={86400}
              value={window}
              onChange={(e) => setWindow(parseInt(e.target.value, 10) || 0)}
              disabled={saving}
              hint={`= ${formatDuration(window)} (30 – 86400s)`}
            />
            <Select
              label="Severity"
              value={severity}
              onChange={(e) => setSeverity(e.target.value as Severity)}
              disabled={saving}
            >
              {SEVERITY_OPTIONS.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </Select>
          </div>
        )}

        {error && (
          <div className="mt-3 text-xs text-red-300 bg-red-500/10 border border-red-500/30 rounded px-2.5 py-1.5">
            {error}
          </div>
        )}

        {isAdmin && (
          <div className="mt-4 flex justify-end gap-2">
            {!editing ? (
              <Button variant="secondary" onClick={startEditing}>
                Edit configuration
              </Button>
            ) : (
              <>
                <Button variant="ghost" onClick={cancelEditing} disabled={saving}>
                  Cancel
                </Button>
                <Button onClick={save} disabled={saving}>
                  {saving ? 'Saving…' : 'Save changes'}
                </Button>
              </>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}