import type { DataFreshness } from '../../types/station';
import { getFreshnessMeta } from '../../utils/aqiUtils';

export function FreshnessBadge({ freshness }: { freshness: DataFreshness }) {
  const meta = getFreshnessMeta(freshness);
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${meta.colorClass}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${meta.dotClass}`} />
      {meta.label}
    </span>
  );
}
