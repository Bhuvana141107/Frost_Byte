import { FlaskConical, Info } from 'lucide-react';

interface DemoModeBannerProps {
  compact?: boolean;
}

export function DemoModeBanner({ compact = false }: DemoModeBannerProps) {
  if (compact) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-300 bg-amber-50 px-2.5 py-1 text-[11px] font-medium text-amber-800">
        <FlaskConical className="h-3 w-3 shrink-0 text-amber-600" />
        <span>DEMO MODE – Illustrative Sample Data</span>
      </span>
    );
  }

  return (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-300/80 bg-amber-50 px-4 py-2.5 text-xs text-amber-900">
      <div className="flex items-center gap-2">
        <FlaskConical className="h-4 w-4 text-amber-600 shrink-0" />
        <span className="font-semibold tracking-wide text-amber-900">
          DEMO MODE – Illustrative Sample Data
        </span>
        <span className="hidden sm:inline text-amber-800/85">
          | Displaying sample winter observations & forecasts. Connect AWS API Gateway in environment variables for backend telemetry.
        </span>
      </div>
      <div className="inline-flex items-center gap-1 text-[11px] text-amber-800">
        <Info className="h-3.5 w-3.5" />
        <span>Not live sensor data</span>
      </div>
    </div>
  );
}
