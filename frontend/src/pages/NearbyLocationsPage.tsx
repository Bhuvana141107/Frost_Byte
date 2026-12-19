import { motion } from 'framer-motion';
import { AlertTriangle, ArrowUpDown, Check, GitCompare, MapPin, Search } from 'lucide-react';
import { useMemo, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { FreshnessBadge } from '../components/common/FreshnessBadge';
import { EmptyState, ErrorState, LoadingSkeleton } from '../components/common/StateFeedback';
import { useStations } from '../hooks/useStations';
import type { DataFreshness } from '../types/station';
import { getAqiMeta } from '../utils/aqiUtils';
import { formatRelativeAge, formatTimestamp } from '../utils/dateUtils';

type SortMode = 'lowest_aqi' | 'nearest' | 'freshest';

const FRESHNESS_RANK: Record<DataFreshness, number> = {
  recent: 0,
  aging: 1,
  stale: 2,
  unavailable: 3,
};

export function NearbyLocationsPage() {
  const { stations, loading, error, retry } = useStations();
  const [search, setSearch] = useState('');
  const [sortMode, setSortMode] = useState<SortMode>('lowest_aqi');
  const [selectedIds, setSelectedIds] = useState<string[]>([
    'st-nr-01',
    'st-hf-01',
    'st-cw-01',
  ]);

  const filteredAndSorted = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = stations.filter(
      (s) =>
        s.name.toLowerCase().includes(q) ||
        s.neighborhood.toLowerCase().includes(q)
    );

    return [...list].sort((a, b) => {
      if (sortMode === 'lowest_aqi') {
        if (a.aqi === null) return 1;
        if (b.aqi === null) return -1;
        return a.aqi - b.aqi;
      }
      if (sortMode === 'nearest') {
        if (a.distanceKm === null && b.distanceKm === null) return 0;
        if (a.distanceKm === null) return 1;
        if (b.distanceKm === null) return -1;
        return a.distanceKm - b.distanceKm;
      }
      const rankDiff = FRESHNESS_RANK[a.freshness] - FRESHNESS_RANK[b.freshness];
      if (rankDiff !== 0) return rankDiff;
      const tA = a.lastObservedAt ? new Date(a.lastObservedAt).getTime() : 0;
      const tB = b.lastObservedAt ? new Date(b.lastObservedAt).getTime() : 0;
      return tB - tA;
    });
  }, [stations, search, sortMode]);

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id].slice(-5)
    );
  };

  const comparisonData = useMemo(
    () =>
      stations
        .filter((s) => selectedIds.includes(s.stationId))
        .map((s) => ({
          name: s.neighborhood,
          AQI: s.aqi,
          'PM2.5': s.pm25,
          PM10: s.pm10,
          isStale: s.freshness === 'stale' || s.freshness === 'unavailable',
        })),
    [stations, selectedIds]
  );

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.3 }}
      className="space-y-6"
    >
      <div>
        <h1 className="text-2xl sm:text-3xl font-bold text-[#183448]">
          Nearby Locations & Comparison
        </h1>
        <p className="text-xs sm:text-sm text-[#718493] mt-0.5">
          Select multiple stations to compare AQI, PM2.5, PM10, distance, and reading freshness.
        </p>
      </div>

      {/* Controls */}
      <div className="glass-panel rounded-2xl p-4 flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#718493]" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search locations or station names..."
            className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] pl-9 pr-3 py-2 text-xs text-[#183448] placeholder:text-[#718493] focus:border-[#397FA8] focus:outline-none"
          />
        </div>

        <div className="flex items-center gap-2">
          <ArrowUpDown className="h-4 w-4 text-[#183448] shrink-0" />
          <select
            value={sortMode}
            onChange={(e) => setSortMode(e.target.value as SortMode)}
            aria-label="Sort stations by"
            className="rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] px-3 py-2 text-xs text-[#183448] focus:border-[#397FA8] focus:outline-none"
          >
            <option value="lowest_aqi">Lowest Reported AQI</option>
            <option value="nearest">Nearest Location</option>
            <option value="freshest">Freshest Reading</option>
          </select>
        </div>
      </div>

      {/* Comparison Chart */}
      <div className="glass-panel rounded-2xl p-5 sm:p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <GitCompare className="h-4 w-4 text-[#183448]" />
            <h2 className="text-base font-bold text-[#183448]">
              Multi-Location Comparison ({comparisonData.length} selected)
            </h2>
          </div>
          <span className="text-[11px] text-[#718493]">
            Click station cards below to add/remove (up to 5)
          </span>
        </div>

        {comparisonData.length === 0 ? (
          <EmptyState
            title="No Locations Selected"
            description="Select at least one monitoring station below to compare AQI, PM2.5, and PM10."
          />
        ) : (
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={comparisonData} margin={{ top: 10, right: 12, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E3EBF0" vertical={false} />
                <XAxis
                  dataKey="name"
                  stroke="#718493"
                  tick={{ fontSize: 11, fill: '#CBD5E1' }}
                  tickLine={false}
                />
                <YAxis stroke="#718493" tick={{ fontSize: 11, fill: '#718493' }} tickLine={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#FFFFFF', color: '#397FA8',
                    borderColor: '#E3EBF0',
                    borderRadius: '12px',
                    fontSize: '12px',
                  }}
                />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Bar dataKey="AQI" fill="#397FA8" radius={[6, 6, 0, 0]} />
                <Bar dataKey="PM2.5" fill="#397FA8" radius={[6, 6, 0, 0]} />
                <Bar dataKey="PM10" fill="#6EAA91" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {/* Station Comparison Cards */}
      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          <LoadingSkeleton className="h-48" />
          <LoadingSkeleton className="h-48" />
          <LoadingSkeleton className="h-48" />
        </div>
      ) : error ? (
        <ErrorState title="Unable to load stations" message={error} onRetry={retry} />
      ) : filteredAndSorted.length === 0 ? (
        <EmptyState
          title="No Matching Locations"
          description={
            stations.length > 0
              ? `No station matched "${search}". Available stations: ${stations.map((s) => s.name).join(', ')}.`
              : 'No monitoring stations are currently stored in the backend.'
          }
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filteredAndSorted.map((station) => {
            const meta = getAqiMeta(station.aqi);
            const isSelected = selectedIds.includes(station.stationId);
            const isOutdated = station.freshness === 'stale' || station.freshness === 'unavailable';

            return (
              <div
                key={station.stationId}
                onClick={() => toggleSelect(station.stationId)}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    toggleSelect(station.stationId);
                  }
                }}
                className={`cursor-pointer rounded-2xl p-5 transition space-y-4 ${
                  isSelected
                    ? 'glass-panel-glow'
                    : 'glass-panel hover:border-[#397FA8]/40'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span
                        className={`flex h-4 w-4 items-center justify-center rounded border text-[10px] ${
                          isSelected
                            ? 'bg-[#397FA8] border-[#397FA8] text-white'
                            : 'border-[#E3EBF0]'
                        }`}
                      >
                        {isSelected && <Check className="h-3 w-3" />}
                      </span>
                      <h3 className="text-sm font-bold text-[#183448]">{station.name}</h3>
                    </div>
                    <p className="text-xs text-[#718493] flex items-center gap-1 mt-1">
                      <MapPin className="h-3 w-3" />
                      {station.neighborhood} •{' '}
                      {station.distanceKm !== null ? `${station.distanceKm} km` : 'Distance unavailable'}
                    </p>
                  </div>

                  <span
                    className={`rounded-xl border px-2.5 py-1 text-sm font-bold tabular-nums ${meta.bgClass} ${meta.textClass} ${meta.borderClass}`}
                  >
                    {station.aqi ?? '—'}
                  </span>
                </div>

                {isOutdated && (
                  <div className="rounded-lg border border-[#F2994A]/35 bg-[#F2994A]/10 px-2.5 py-1.5 text-[11px] text-[#F2994A] flex items-center gap-1.5">
                    <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                    <span>
                      {station.freshness === 'unavailable'
                        ? 'Observation unavailable (sensor offline)'
                        : 'Outdated reading — not current'}
                    </span>
                  </div>
                )}

                <div className="grid grid-cols-2 gap-2.5 text-xs">
                  <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-2.5">
                    <p className="text-[10px] text-[#718493]">PM2.5</p>
                    <p className="font-bold text-[#183448] tabular-nums mt-0.5">
                      {station.pm25 !== null ? `${station.pm25} µg/m³` : 'Unavailable'}
                    </p>
                  </div>
                  <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-2.5">
                    <p className="text-[10px] text-[#718493]">PM10</p>
                    <p className="font-bold text-[#183448] tabular-nums mt-0.5">
                      {station.pm10 !== null ? `${station.pm10} µg/m³` : 'Unavailable'}
                    </p>
                  </div>
                </div>

                <div className="flex items-center justify-between pt-1 border-t border-[#E3EBF0] text-[11px]">
                  <FreshnessBadge freshness={station.freshness} />
                  <span className="text-[#718493]">
                    {formatTimestamp(station.lastObservedAt)} ({formatRelativeAge(station.lastObservedAt)})
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </motion.div>
  );
}
