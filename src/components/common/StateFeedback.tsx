import { AlertCircle, Database, RefreshCw } from 'lucide-react';

export function LoadingSkeleton({ className = 'h-48' }: { className?: string }) {
  return (
    <div
      className={`animate-pulse rounded-2xl bg-[#F7FAFC] border border-[#E3EBF0]/30 ${className}`}
      aria-busy="true"
      aria-label="Loading content"
    />
  );
}

export function ErrorState({
  title = 'Unable to load data',
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="glass-panel rounded-2xl p-6 border-[#EB5757]/30 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
      <div className="flex items-start gap-3">
        <div className="rounded-xl bg-[#EB5757]/15 p-2.5 text-[#EB5757]">
          <AlertCircle className="h-5 w-5" />
        </div>
        <div>
          <h3 className="text-sm font-semibold text-[#183448]">{title}</h3>
          <p className="text-xs text-[#183448] mt-1">{message}</p>
        </div>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex items-center gap-1.5 rounded-xl border border-[#E3EBF0] bg-[#EAF4FA] px-3.5 py-2 text-xs font-medium text-[#183448] hover:border-[#397FA8]/50 transition shrink-0"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="glass-panel rounded-2xl p-8 text-center space-y-2">
      <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-xl bg-[#EAF4FA] text-[#718493]">
        <Database className="h-5 w-5" />
      </div>
      <h3 className="text-sm font-semibold text-[#183448]">{title}</h3>
      <p className="text-xs text-[#718493] max-w-md mx-auto">{description}</p>
    </div>
  );
}
