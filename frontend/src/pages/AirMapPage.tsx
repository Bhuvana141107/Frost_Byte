import { motion } from 'framer-motion';
import {
  AlertCircle,
  Compass,
  Layers,
  MapPin,
  Maximize2,
  Minus,
  Plus,
  Search,
} from 'lucide-react';
import { useMemo, useState } from 'react';
import { FreshnessBadge } from '../components/common/FreshnessBadge';
import { ErrorState, LoadingSkeleton } from '../components/common/StateFeedback';
import { useAppContext } from '../context/AppContext';
import { useLocation } from '../hooks/useLocation';
import { useStations } from '../hooks/useStations';
import { getAqiMeta } from '../utils/aqiUtils';
import { formatRelativeAge, formatTimestamp } from '../utils/dateUtils';

export function AirMapPage() {
  const { selectedLocationId, setSelectedLocationId } = useAppContext();
  const { stations, loading, error, retry } = useStations();
  const locationStatus = useLocation();

  const [searchQuery, setSearchQuery] = useState('');
  const [selectedStationId, setSelectedStationId] = useState<string | null>(null);
  const [zoom, setZoom] = useState(1);

  const filteredStations = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return stations;
    return stations.filter(
      (s) =>
        s.name.toLowerCase().includes(q) ||
        s.neighborhood.toLowerCase().includes(q) ||
        s.city.toLowerCase().includes(q)
    );
  }, [stations, searchQuery]);

  const activeStation = useMemo(() => {
    if (selectedStationId) {
      return stations.find((s) => s.stationId === selectedStationId) ?? stations[0] ?? null;
    }
    return (
      stations.find((s) => s.locationId === selectedLocationId) ?? stations[0] ?? null
    );
  }, [stations, selectedStationId, selectedLocationId]);

  // Project station lat/lng into normalized 2D viewport coordinates (10%..90%)
  const projectedStations = useMemo(() => {
    const validAll = stations.filter(
      (s): s is typeof s & { latitude: number; longitude: number } =>
        s.latitude !== null && s.longitude !== null
    );
    const validFiltered = filteredStations.filter(
      (s): s is typeof s & { latitude: number; longitude: number } =>
        s.latitude !== null && s.longitude !== null
    );
    if (validFiltered.length === 0 || validAll.length === 0) return [];
    const lats = validAll.map((s) => s.latitude);
    const lngs = validAll.map((s) => s.longitude);
    const minLat = Math.min(...lats);
    const maxLat = Math.max(...lats);
    const minLng = Math.min(...lngs);
    const maxLng = Math.max(...lngs);
    const latSpan = Math.max(0.02, maxLat - minLat);
    const lngSpan = Math.max(0.02, maxLng - minLng);

    return validFiltered.map((s) => {
      const x = 14 + ((s.longitude - minLng) / lngSpan) * 72;
      const y = 84 - ((s.latitude - minLat) / latSpan) * 68;
      return { station: s, x, y };
    });
  }, [filteredStations, stations]);

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.3 }}
      className="space-y-6"
    >
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold text-[#183448]">
            Interactive Air Quality Map
          </h1>
          <p className="text-xs sm:text-sm text-[#718493] mt-0.5">
            AWS-native spatial monitoring via Amazon Location Service
          </p>
        </div>
        <div className="inline-flex items-center gap-2 rounded-xl border border-[#E3EBF0] bg-white px-3 py-1.5 text-xs text-[#183448]">
          <Layers className="h-3.5 w-3.5 text-[#183448]" />
          <span>
            Map Resource:{' '}
            <strong className="text-[#183448]">
              {locationStatus.configured ? locationStatus.mapName : 'Unconfigured (Demo Topology)'}
            </strong>
          </span>
        </div>
      </div>

      {/* Honest Amazon Location Service Status Banner when unconfigured */}
      {!locationStatus.configured && (
        <div className="rounded-2xl border border-[#397FA8]/30 bg-[#397FA8]/8 px-4 py-3.5 flex items-start gap-3 text-xs text-[#183448]">
          <AlertCircle className="h-4 w-4 text-[#183448] shrink-0 mt-0.5" />
          <div className="space-y-1">
            <p className="font-semibold text-[#183448]">
              Amazon Location Service Map Not Configured — Displaying Interactive Demo Topology
            </p>
            <p className="text-[#183448]">
              {locationStatus.message} Configure <code className="text-[#183448]">VITE_AWS_REGION</code> and{' '}
              <code className="text-[#183448]">VITE_LOCATION_MAP_NAME</code> to bind your AWS-managed
              map resource. Third-party map providers are strictly disabled.
            </p>
          </div>
        </div>
      )}

      {loading ? (
        <LoadingSkeleton className="h-[520px]" />
      ) : error ? (
        <ErrorState title="Map Data Error" message={error} onRetry={retry} />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Spatial Canvas */}
          <div className="lg:col-span-8 glass-panel-glow rounded-3xl p-4 sm:p-5 flex flex-col space-y-4">
            {/* Map Toolbar */}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="relative flex-1 min-w-[200px]">
                <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#718493]" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search station or neighborhood..."
                  className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] pl-9 pr-3 py-2 text-xs text-[#183448] placeholder:text-[#718493] focus:border-[#397FA8] focus:outline-none"
                  aria-label="Search map stations"
                />
              </div>

              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setZoom((z) => Math.min(1.8, Number((z + 0.2).toFixed(1))))}
                  className="rounded-lg border border-[#E3EBF0] bg-[#F7FAFC] p-2 text-[#183448] hover:text-[#183448] hover:border-[#397FA8]/50 transition"
                  aria-label="Zoom in"
                >
                  <Plus className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={() => setZoom((z) => Math.max(0.8, Number((z - 0.2).toFixed(1))))}
                  className="rounded-lg border border-[#E3EBF0] bg-[#F7FAFC] p-2 text-[#183448] hover:text-[#183448] hover:border-[#397FA8]/50 transition"
                  aria-label="Zoom out"
                >
                  <Minus className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={() => setZoom(1)}
                  className="rounded-lg border border-[#E3EBF0] bg-[#F7FAFC] p-2 text-[#183448] hover:text-[#183448] hover:border-[#397FA8]/50 transition"
                  aria-label="Reset zoom"
                >
                  <Maximize2 className="h-4 w-4" />
                </button>
              </div>
            </div>

            {/* Interactive Coordinate Viewport */}
            <div className="relative h-[400px] sm:h-[460px] rounded-2xl border border-[#E3EBF0] bg-[#EAF4FA] overflow-hidden">
              {/* Topographic & Coordinate Grid */}
              <div
                className="absolute inset-0 transition-transform duration-300 origin-center"
                style={{ transform: `scale(${zoom})` }}
              >
                <svg
                  className="absolute inset-0 h-full w-full opacity-35"
                  xmlns="http://www.w3.org/2000/svg"
                >
                  <defs>
                    <pattern id="mapGrid" width="40" height="40" patternUnits="userSpaceOnUse">
                      <path
                        d="M 40 0 L 0 0 0 40"
                        fill="none"
                        stroke="rgba(57,127,168,0.16)"
                        strokeWidth="0.7"
                      />
                    </pattern>
                  </defs>
                  <rect width="100%" height="100%" fill="url(#mapGrid)" />
                  {/* Subtle contour rings */}
                  <circle
                    cx="50%"
                    cy="50%"
                    r="120"
                    fill="none"
                    stroke="rgba(185,223,234,0.18)"
                    strokeDasharray="6 6"
                  />
                  <circle
                    cx="50%"
                    cy="50%"
                    r="210"
                    fill="none"
                    stroke="rgba(57,127,168,0.12)"
                    strokeDasharray="4 8"
                  />
                </svg>

                {/* Station Markers */}
                {projectedStations.map(({ station, x, y }) => {
                  const meta = getAqiMeta(station.aqi);
                  const isSelected = activeStation?.stationId === station.stationId;
                  return (
                    <button
                      key={station.stationId}
                      type="button"
                      onClick={() => {
                        setSelectedStationId(station.stationId);
                        setSelectedLocationId(station.locationId);
                      }}
                      style={{ left: `${x}%`, top: `${y}%` }}
                      className="absolute -translate-x-1/2 -translate-y-1/2 group focus:outline-none z-10"
                      aria-label={`Select station ${station.name}`}
                    >
                      {isSelected && (
                        <span
                          className="absolute -inset-2.5 rounded-full animate-ping opacity-40"
                          style={{ backgroundColor: meta.color }}
                        />
                      )}
                      <div
                        className={`relative flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-bold shadow-lg transition-transform ${
                          isSelected
                            ? 'scale-110 ring-2 ring-white bg-[#F7FAFC]'
                            : 'bg-white/95 hover:scale-105'
                        }`}
                        style={{ borderColor: meta.color, color: meta.color }}
                      >
                        <span
                          className="h-2 w-2 rounded-full"
                          style={{ backgroundColor: meta.color }}
                        />
                        <span className="tabular-nums text-[#183448]">{station.aqi ?? '—'}</span>
                      </div>
                      <span className="mt-1 block whitespace-nowrap rounded bg-white/90 px-1.5 py-0.5 text-[10px] text-[#183448] opacity-90 group-hover:opacity-100">
                        {station.neighborhood}
                      </span>
                    </button>
                  );
                })}
              </div>

              {/* Compass & Scale */}
              <div className="absolute top-3 left-3 rounded-lg bg-white/85 border border-[#E3EBF0] px-2.5 py-1 text-[10px] text-[#718493] flex items-center gap-1.5">
                <Compass className="h-3.5 w-3.5 text-[#183448]" />
                <span>Zoom: {Math.round(zoom * 100)}%</span>
              </div>
            </div>

            {/* Map Legend */}
            <div className="flex flex-wrap items-center justify-between gap-3 pt-1 text-[11px] text-[#183448]">
              <div className="flex flex-wrap items-center gap-4">
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-full bg-[#6EAA91]" /> Better (0–50)
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-full bg-[#F2C94C]" /> Moderate (51–100)
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-full bg-[#F2994A]" /> Poorer (101–150)
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-full bg-[#EB5757]" /> Very Poor (151+)
                </span>
              </div>
              <span className="text-[#718493]">Click any marker to inspect station telemetry</span>
            </div>
          </div>

          {/* Selected Station Detail Panel */}
          <div className="lg:col-span-4 space-y-4">
            {activeStation ? (
              <div className="glass-panel rounded-3xl p-6 space-y-5">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-[11px] uppercase tracking-wider text-[#183448] font-semibold">
                      Selected Station
                    </p>
                    <h2 className="text-lg font-bold text-[#183448] mt-0.5">{activeStation.name}</h2>
                    <p className="text-xs text-[#718493] flex items-center gap-1 mt-0.5">
                      <MapPin className="h-3.5 w-3.5" />
                      {activeStation.neighborhood} •{' '}
                      {activeStation.distanceKm !== null
                        ? `${activeStation.distanceKm} km`
                        : 'Distance unavailable'}
                    </p>
                  </div>
                  <FreshnessBadge freshness={activeStation.freshness} />
                </div>

                {(() => {
                  const meta = getAqiMeta(activeStation.aqi);
                  return (
                    <div className="rounded-2xl bg-[#F7FAFC] border border-[#E3EBF0] p-4 flex items-center justify-between">
                      <div>
                        <p className="text-[11px] text-[#718493]">Reported AQI</p>
                        <p className="text-3xl font-bold tabular-nums text-[#183448] mt-0.5">
                          {activeStation.aqi ?? '—'}
                        </p>
                      </div>
                      <span
                        className={`rounded-full border px-3 py-1 text-xs font-semibold ${meta.bgClass} ${meta.textClass} ${meta.borderClass}`}
                      >
                        {meta.category}
                      </span>
                    </div>
                  );
                })()}

                <div className="grid grid-cols-2 gap-3">
                  <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3">
                    <p className="text-[11px] text-[#718493]">PM2.5</p>
                    <p className="text-lg font-bold text-[#183448] tabular-nums mt-0.5">
                      {activeStation.pm25 !== null ? `${activeStation.pm25}` : '—'}
                      <span className="text-[11px] font-normal text-[#718493] ml-1">µg/m³</span>
                    </p>
                  </div>
                  <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3">
                    <p className="text-[11px] text-[#718493]">PM10</p>
                    <p className="text-lg font-bold text-[#183448] tabular-nums mt-0.5">
                      {activeStation.pm10 !== null ? `${activeStation.pm10}` : '—'}
                      <span className="text-[11px] font-normal text-[#718493] ml-1">µg/m³</span>
                    </p>
                  </div>
                </div>

                <div className="space-y-2 text-xs text-[#183448] pt-1 border-t border-[#E3EBF0]">
                  <div className="flex justify-between">
                    <span className="text-[#718493]">Last Observation</span>
                    <span>{formatTimestamp(activeStation.lastObservedAt)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#718493]">Age</span>
                    <span>{formatRelativeAge(activeStation.lastObservedAt)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#718493]">Coordinates</span>
                    <span className="font-mono">
                      {activeStation.latitude !== null && activeStation.longitude !== null
                        ? `${activeStation.latitude.toFixed(4)}, ${activeStation.longitude.toFixed(4)}`
                        : 'Unavailable'}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#718493]">Source</span>
                    <span className="text-right">{activeStation.source}</span>
                  </div>
                </div>
              </div>
            ) : null}

            {/* Quick Station List */}
            <div className="glass-panel rounded-2xl p-4 space-y-2.5 max-h-64 overflow-y-auto">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#718493]">
                Stations ({filteredStations.length})
              </h3>
              {filteredStations.map((st) => {
                const m = getAqiMeta(st.aqi);
                const selected = activeStation?.stationId === st.stationId;
                return (
                  <button
                    key={st.stationId}
                    type="button"
                    onClick={() => {
                      setSelectedStationId(st.stationId);
                      setSelectedLocationId(st.locationId);
                    }}
                    className={`w-full text-left rounded-xl px-3 py-2 text-xs flex items-center justify-between transition ${
                      selected
                        ? 'bg-[#397FA8]/15 border border-[#397FA8]/40 text-[#183448]'
                        : 'bg-[#F7FAFC] border border-transparent hover:bg-[#EAF4FA] text-[#183448]'
                    }`}
                  >
                    <span className="truncate font-medium pr-2">{st.name}</span>
                    <span className={`font-bold tabular-nums shrink-0 ${m.textClass}`}>
                      {st.aqi ?? '—'}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </motion.div>
  );
}
