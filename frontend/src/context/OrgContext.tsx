import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import * as orgService from '../services/organizations';
import type { Organization } from '../types/api';

const SELECTED_KEY = 'sla.selected_org_id';

interface OrgContextValue {
  organizations: Organization[];
  selectedOrg: Organization | null;
  loading: boolean;
  error: string | null;
  selectOrg: (id: string) => void;
  refresh: () => Promise<void>;
  createOrg: (name: string) => Promise<Organization>;
}

const OrgContext = createContext<OrgContextValue | null>(null);

export function OrgProvider({ children }: { children: ReactNode }) {
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(() =>
    localStorage.getItem(SELECTED_KEY),
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const list = await orgService.listOrganizations();
      setOrganizations(list);
      // Reconcile selection against the fresh list.
      setSelectedId((current) => {
        const stillValid = current !== null && list.some((o) => o.id === current);
        const next = stillValid ? current : (list[0]?.id ?? null);
        if (next) localStorage.setItem(SELECTED_KEY, next);
        else localStorage.removeItem(SELECTED_KEY);
        return next;
      });
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const selectOrg = useCallback((id: string) => {
    setSelectedId(id);
    localStorage.setItem(SELECTED_KEY, id);
  }, []);

  const createOrg = useCallback(
    async (name: string) => {
      const org = await orgService.createOrganization(name);
      // Refresh first so `organizations` includes the new org before we
      // select it — otherwise `selectedOrg` would briefly resolve to null.
      await refresh();
      selectOrg(org.id);
      return org;
    },
    [refresh, selectOrg],
  );

  const selectedOrg = useMemo(
    () => organizations.find((o) => o.id === selectedId) ?? null,
    [organizations, selectedId],
  );

  return (
    <OrgContext.Provider
      value={{
        organizations,
        selectedOrg,
        loading,
        error,
        selectOrg,
        refresh,
        createOrg,
      }}
    >
      {children}
    </OrgContext.Provider>
  );
}

export function useOrg(): OrgContextValue {
  const ctx = useContext(OrgContext);
  if (!ctx) throw new Error('useOrg must be used inside OrgProvider');
  return ctx;
}

/**
 * For pages that assume an organization is selected. Throws on misuse —
 * pages that legitimately handle the "no org yet" case should use `useOrg`
 * and render their own empty state (see Overview page in 6.3).
 */
export function useRequireOrg(): Organization {
  const { selectedOrg } = useOrg();
  if (!selectedOrg) throw new Error('useRequireOrg called with no org selected');
  return selectedOrg;
}