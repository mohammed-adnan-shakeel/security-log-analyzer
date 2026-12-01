import { ShieldAlert } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { Button, Input } from '../components/ui';
import { useAuth } from '../context/AuthContext';

export default function Login() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from =
    (location.state as { from?: { pathname: string } } | null)?.from?.pathname ?? '/';

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Already authenticated — bounce to destination.
  if (user) return <Navigate to={from} replace />;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
      navigate(from, { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-full flex items-center justify-center px-4 bg-surface-900">
      <div className="w-full max-w-sm">
        <div className="flex items-center justify-center mb-8">
          <ShieldAlert className="w-8 h-8 text-emerald-400 mr-3" />
          <div>
            <div className="text-lg font-semibold text-slate-100">
              Security Log Analyzer
            </div>
            <div className="text-xs text-slate-500">Sign in to continue</div>
          </div>
        </div>

        <form
          onSubmit={onSubmit}
          className="bg-surface-800 border border-surface-700 rounded-lg p-6 space-y-4"
        >
          <Input
            label="Email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            autoFocus
          />
          <Input
            label="Password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />

          {error && (
            <div className="text-xs text-red-300 bg-red-500/10 border border-red-500/30 rounded px-3 py-2">
              {error}
            </div>
          )}

          <Button type="submit" disabled={submitting} className="w-full">
            {submitting ? 'Signing in…' : 'Sign in'}
          </Button>

          <div className="text-xs text-slate-500 text-center">
            No account?{' '}
            <Link to="/register" className="text-emerald-400 hover:underline">
              Register
            </Link>
          </div>
        </form>
      </div>
    </div>
  );
}