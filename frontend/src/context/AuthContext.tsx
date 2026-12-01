import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react';
import * as authService from '../services/auth';
import { AuthExpiredError, tokens } from '../lib/api';
import type { User } from '../types/api';

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  // Bootstrap: try to resolve the current user from a stored token.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      if (!tokens.access) {
        if (!cancelled) setLoading(false);
        return;
      }
      try {
        const me = await authService.fetchMe();
        if (!cancelled) setUser(me);
      } catch (e) {
        // Both branches end with user=null: cannot verify session.
        // - AuthExpiredError → refresh failed, tokens already cleared.
        // - any other error → network problem, tokens kept for next reload.
        if (!cancelled) setUser(null);
        if (e instanceof AuthExpiredError) {
          // already handled — tokens cleared by lib/api.ts
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  // Global session-expired listener.
  useEffect(() => {
    const handler = () => setUser(null);
    window.addEventListener('auth:expired', handler);
    return () => window.removeEventListener('auth:expired', handler);
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const pair = await authService.login(email, password);
    tokens.set(pair.access_token, pair.refresh_token);
    const me = await authService.fetchMe();
    setUser(me);
  }, []);

  const register = useCallback(
    async (email: string, password: string, fullName: string) => {
      await authService.register(email, password, fullName);
      // Backend does not return tokens from /register — auto-login.
      const pair = await authService.login(email, password);
      tokens.set(pair.access_token, pair.refresh_token);
      const me = await authService.fetchMe();
      setUser(me);
    },
    [],
  );

  const logout = useCallback(async () => {
    const refresh = tokens.refresh;
    try {
      if (refresh) await authService.revokeRefreshToken(refresh);
    } catch {
      // Best-effort — local session dies regardless.
    }
    tokens.clear();
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}