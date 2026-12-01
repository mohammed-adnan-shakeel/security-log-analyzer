import type {
  ButtonHTMLAttributes,
  InputHTMLAttributes,
  ReactNode,
  SelectHTMLAttributes,
} from 'react';
import type { AlertStatus, Severity } from '../types/api';

// ---------------------------------------------------------------------------
// Button
// ---------------------------------------------------------------------------
type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger';

const BUTTON_CLASSES: Record<ButtonVariant, string> = {
  primary:
    'bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-medium disabled:opacity-50',
  secondary:
    'bg-surface-700 hover:bg-surface-600 text-slate-200 border border-surface-600 disabled:opacity-50',
  ghost:
    'text-slate-400 hover:text-slate-100 hover:bg-surface-700 disabled:opacity-50',
  danger: 'bg-red-600 hover:bg-red-500 text-white disabled:opacity-50',
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
}

export function Button({ variant = 'primary', className = '', ...props }: ButtonProps) {
  return (
    <button
      {...props}
      className={`inline-flex items-center justify-center gap-2 px-3.5 py-2 rounded-md text-sm transition-colors disabled:cursor-not-allowed ${BUTTON_CLASSES[variant]} ${className}`}
    />
  );
}

// ---------------------------------------------------------------------------
// Input
// ---------------------------------------------------------------------------
interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  hint?: string;
}

export function Input({ label, hint, className = '', ...props }: InputProps) {
  return (
    <label className="block">
      {label && (
        <span className="block text-xs font-medium text-slate-400 mb-1.5">{label}</span>
      )}
      <input
        {...props}
        className={`w-full bg-surface-900 border border-surface-600 rounded-md px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-emerald-500/60 focus:ring-2 focus:ring-emerald-500/20 ${className}`}
      />
      {hint && <span className="block text-xs text-slate-500 mt-1">{hint}</span>}
    </label>
  );
}

// ---------------------------------------------------------------------------
// Select
// ---------------------------------------------------------------------------
interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label?: string;
}

export function Select({ label, children, className = '', ...props }: SelectProps) {
  return (
    <label className="block">
      {label && (
        <span className="block text-xs font-medium text-slate-400 mb-1.5">{label}</span>
      )}
      <select
        {...props}
        className={`w-full bg-surface-900 border border-surface-600 rounded-md px-3 py-2 text-sm text-slate-100 focus:outline-none focus:border-emerald-500/60 ${className}`}
      >
        {children}
      </select>
    </label>
  );
}

// ---------------------------------------------------------------------------
// Card
// ---------------------------------------------------------------------------
export function Card({
  children,
  className = '',
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={`bg-surface-800 border border-surface-700 rounded-lg ${className}`}>
      {children}
    </div>
  );
}

export function CardHeader({ title, action }: { title: string; action?: ReactNode }) {
  return (
    <div className="flex items-center justify-between px-5 py-3 border-b border-surface-700">
      <h2 className="text-sm font-medium text-slate-200">{title}</h2>
      {action}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Badges
// ---------------------------------------------------------------------------
const SEVERITY_CLASSES: Record<Severity, string> = {
  critical: 'bg-red-500/15 text-red-300 border-red-500/30',
  high: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  medium: 'bg-yellow-500/15 text-yellow-200 border-yellow-500/30',
  low: 'bg-blue-500/15 text-blue-300 border-blue-500/30',
  info: 'bg-slate-500/15 text-slate-300 border-slate-500/30',
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium uppercase tracking-wider border ${SEVERITY_CLASSES[severity] ?? SEVERITY_CLASSES.info}`}
    >
      {severity}
    </span>
  );
}

const STATUS_CLASSES: Record<AlertStatus, string> = {
  new: 'bg-red-500/15 text-red-300 border-red-500/30',
  acknowledged: 'bg-blue-500/15 text-blue-300 border-blue-500/30',
  investigating: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  resolved: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  false_positive: 'bg-slate-500/15 text-slate-400 border-slate-500/30',
};

export function StatusBadge({ status }: { status: AlertStatus }) {
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium capitalize border ${STATUS_CLASSES[status] ?? STATUS_CLASSES.new}`}
    >
      {status.replace('_', ' ')}
    </span>
  );
}

// ---------------------------------------------------------------------------
// States
// ---------------------------------------------------------------------------
export function Spinner() {
  return (
    <div className="flex items-center justify-center py-12">
      <div className="w-6 h-6 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin" />
    </div>
  );
}

export function EmptyState({
  title,
  description,
}: {
  title: string;
  description?: string;
}) {
  return (
    <div className="px-6 py-12 text-center">
      <p className="text-sm text-slate-300 font-medium">{title}</p>
      {description && <p className="mt-1 text-xs text-slate-500">{description}</p>}
    </div>
  );
}

export function ErrorState({ message }: { message: string }) {
  return (
    <div className="mx-4 my-3 px-3 py-2 rounded border border-red-500/30 bg-red-500/10 text-red-300 text-sm">
      {message}
    </div>
  );
}