interface Props {
  title: string;
  phase: string;
}

export default function PlaceholderPage({ title, phase }: Props) {
  return (
    <div className="p-8 max-w-4xl">
      <h1 className="text-2xl font-semibold text-slate-100">{title}</h1>
      <p className="text-sm text-slate-400 mt-1">
        This page will be implemented in Phase {phase}.
      </p>
      <div className="mt-6 bg-surface-800 border border-dashed border-surface-600 rounded-lg p-10 text-center">
        <p className="text-slate-500 text-sm">Coming soon</p>
      </div>
    </div>
  );
}