import { X } from 'lucide-react';
import { useEffect, type ReactNode } from 'react';

interface ModalProps {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  maxWidth?: string;
  /**
   * When false, the X button is hidden and Escape is ignored.
   * Use for irreversible-action dialogs where accidental dismissal
   * would cause data loss (e.g. one-time credential display).
   */
  dismissible?: boolean;
}

export function Modal({
  open,
  title,
  onClose,
  children,
  maxWidth = 'max-w-md',
  dismissible = true,
}: ModalProps) {
  useEffect(() => {
    if (!open || !dismissible) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose, dismissible]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60">
      <div
        className={`bg-surface-800 border border-surface-700 rounded-lg w-full ${maxWidth} shadow-xl`}
      >
        <div className="flex items-center justify-between px-5 py-3 border-b border-surface-700">
          <h2 className="text-sm font-medium text-slate-100">{title}</h2>
          {dismissible && (
            <button
              onClick={onClose}
              className="text-slate-500 hover:text-slate-200 transition-colors"
              aria-label="Close"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  );
}