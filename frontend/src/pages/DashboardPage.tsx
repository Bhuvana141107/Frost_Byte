import { motion } from 'framer-motion';
import {
  Activity,
  CloudSun,
  Compass,
  Droplets,
  MapPin,
  Minus,
  Radio,
  Thermometer,
  TrendingDown,
  TrendingUp,
  Wind,
  X,
} from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { FreshnessBadge } from '../components/common/FreshnessBadge';
import { EmptyState, ErrorState, LoadingSkeleton } from '../components/common/StateFeedback';
import { AqiGauge } from '../components/dashboard/AqiGauge';
import { ClearAirRecommendationCard } from '../components/recommendations/ClearAirRecommendationCard';
import { useAppContext } from '../context/AppContext';
import { useAirQuality } from '../hooks/useAirQuality';
import { useRecommendations } from '../hooks/useRecommendations';
import { useStations } from '../hooks/useStations';
import type { MonitoringStation } from '../types/station';
import { formatTemp, getAqiMeta } from '../utils/aqiUtils';
import { formatRelativeAge, formatTimestamp } from '../utils/dateUtils';

export function DashboardPage() {
  const { selectedLocationId, setSelectedLocationId, preferences } = useAppContext();
  const {
    observation,
    loading: obsLoading,
    error: obsError,
    retry: retryObs,
  } = useAirQuality(selectedLocationId);
  const {
    recommendation,
    loading: recLoading,
    error: recError,
    retry: retryRec,
  } = useRecommendations({
    locationId: selectedLocationId,
    hours: 24,
    durationHours: preferences.preferredDurationHours,
    activity: preferences.preferredActivity,
    preference: preferences.planningPreference,
  });
  const { stations, loading: stLoading, error: stError, retry: retryStations } = useStations();

  const [selectedStationModal, setSelectedStationModal] = useState<MonitoringStation | null>(null);

  // Compute comparison only when previousAqi is valid
  const renderComparison = () => {
    if (!observation || observation.aqi === null || observation.previousAqi === null) {
      return (
        <span className="text-xs text-[#718493]">
          Previous reading unavailable for comparison
        </span>
      );
    }
    const delta = observation.aqi - observation.previousAqi;
    if (delta === 0) {
      return (
        <span className="inline-flex items-center gap-1 text-xs font-medium text-[#183448]">
          <Minus className="h-3.5 w-3.5" /> Unchanged from prior reading ({observation.previousAqi})
        </span>
      );
    }
    const pct = Math.round((Math.abs(delta) / observation.previousAqi) * 100);
    return delta < 0 ? (
      <span className="inline-flex items-center gap-1 text-xs font-medium text-[#6EAA91]">
        <TrendingDown className="h-3.5 w-3.5" />
        {Math.abs(delta)} AQI points lower ({pct}% lower vs prior {observation.previousAqi})
      </span>
    ) : (
      <span className="inline-flex items-center gap-1 text-xs font-medium text-[#F2994A]">
        <TrendingUp className="h-3.5 w-3.5" />
        +{delta} AQI points higher ({pct}% higher vs prior {observation.previousAqi})
      </span>
    );
  };

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.3 }}
      className="space-y-6"
    >
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold text-[#183448]">
            Air Quality Overview
          </h1>
          <p className="text-xs sm:text-sm text-[#718493] mt-0.5">
            {observation?.locationName ?? 'Selected Location'} — Monitoring, Forecast & Clear Air Window
          </p>
        </div>
        <Link
          to="/dashboard/clear-air-window"
          className="text-xs font-semibold text-[#183448] hover:underline"
        >
          Open Full Prediction Engine →
        </Link>
      </div>

      {/* C. CLEAR AIR WINDOW RECOMMENDATION (Most Prominent Component) */}
      {recLoading ? (
        <LoadingSkeleton className="h-60" />
      ) : recError ? (
        <ErrorState title="Recommendation Engine Unavailable" message={recError} onRetry={retryRec} />
      ) : recommendation ? (
        <ClearAirRecommendationCard recommendation={recommendation} />
      ) : null}

      {/* A. Current Air Quality + B. Insights & D. Weather */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-6">
          {obsLoading ? (
            <LoadingSkeleton className="h-80" />
          ) : obsError ? (
            <ErrorState title="Observation Error" message={obsError} onRetry={retryObs} />
          ) : observation ? (
            <AqiGauge observation={observation} />
          ) : (
            <EmptyState
              title="No Observation Available"
              description="No air-quality observations were returned for this location."
            />
          )}
        </div>

        <div className="lg:col-span-6 flex flex-col gap-6">
          {/* B. Air Quality Insights */}
          <div className="glass-panel rounded-2xl p-6 space-y-4 flex-1">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Activity className="h-4 w-4 text-[#397FA8]" />
                <h2 className="text-sm font-semibold uppercase tracking-wider text-[#183448]">
                  Air Quality Insights
                </h2>
              </div>
              {observation && (
                <span className="text-[11px] font-medium uppercase tracking-wider text-[#183448]">
                  Trend: {observation.trend.replace('_', ' ')}
                </span>
              )}
            </div>

            {obsLoading ? (
              <LoadingSkeleton className="h-28" />
            ) : observation ? (
              <div className="space-y-3">
                <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3.5">
                  <p className="text-[11px] text-[#718493] mb-1">Comparison with Prior Reading</p>
                  {renderComparison()}
                </div>
                <p className="text-xs sm:text-sm text-[#183448] leading-relaxed">
                  {observation.explanation}
                </p>
                <div className="grid grid-cols-2 gap-3 pt-1">
                  <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] px-3 py-2 text-xs">
                    <span className="text-[#718493]">NO₂: </span>
                    <span className="font-semibold text-[#183448]">
                      {observation.no2 !== undefined && observation.no2 !== null
                        ? `${observation.no2} ppb`
                        : '—'}
                    </span>
                  </div>
                  <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] px-3 py-2 text-xs">
                    <span className="text-[#718493]">O₃: </span>
                    <span className="font-semibold text-[#183448]">
                      {observation.o3 !== undefined && observation.o3 !== null
                        ? `${observation.o3} ppb`
                        : '—'}
                    </span>
                  </div>
                </div>
              </div>
            ) : (
              <p className="text-xs text-[#718493]">No insight data available.</p>
            )}
          </div>

          {/* D. Weather Conditions */}
          <div className="glass-panel rounded-2xl p-6 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <CloudSun className="h-4 w-4 text-[#183448]" />
                <h2 className="text-sm font-semibold uppercase tracking-wider text-[#183448]">
                  Weather Conditions
                </h2>
              </div>
              <span className="text-[11px] text-[#718493]">
                {observation?.weather?.source ?? 'Backend Record'}
              </span>
            </div>

            {obsLoading ? (
              <LoadingSkeleton className="h-24" />
            ) : observation?.weather ? (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3">
                  <div className="flex items-center gap-1.5 text-[11px] text-[#718493]">
                    <Thermometer className="h-3.5 w-3.5 text-[#183448]" />
                    <span>Temp</span>
                  </div>
                  <p className="text-base font-bold text-[#183448] mt-1 tabular-nums">
                    {formatTemp(observation.weather.temperatureC, preferences.tempUnit)}
                  </p>
                </div>
                <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3">
                  <div className="flex items-center gap-1.5 text-[11px] text-[#718493]">
                    <Droplets className="h-3.5 w-3.5 text-[#397FA8]" />
                    <span>Humidity</span>
                  </div>
                  <p className="text-base font-bold text-[#183448] mt-1 tabular-nums">
                    {observation.weather.humidityPercent !== null
                      ? `${observation.weather.humidityPercent}%`
                      : '—'}
                  </p>
                </div>
                <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3">
                  <div className="flex items-center gap-1.5 text-[11px] text-[#718493]">
                    <Wind className="h-3.5 w-3.5 text-[#6EAA91]" />
                    <span>Wind</span>
                  </div>
                  <p className="text-base font-bold text-[#183448] mt-1 tabular-nums">
                    {observation.weather.windSpeedKmh !== null
                      ? `${observation.weather.windSpeedKmh} km/h`
                      : '—'}
                  </p>
                </div>
                <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3">
                  <div className="flex items-center gap-1.5 text-[11px] text-[#718493]">
                    <Compass className="h-3.5 w-3.5 text-[#F2C94C]" />
                    <span>Condition</span>
                  </div>
                  <p className="text-xs font-semibold text-[#183448] mt-1.5 leading-snug">
                    {observation.weather.condition ?? 'Unavailable'}
                  </p>
                </div>
              </div>
            ) : (
              <p className="text-xs text-[#718493]">
                Weather parameters are unavailable from the backend for this station.
              </p>
            )}
          </div>
        </div>
      </div>

      {/* E. Nearby Stations */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Radio className="h-4 w-4 text-[#183448]" />
            <h2 className="text-base font-bold text-[#183448]">Nearby Monitoring Stations</h2>
          </div>
          <Link
            to="/dashboard/nearby"
            className="text-xs font-semibold text-[#183448] hover:underline"
          >
            Compare All Stations →
          </Link>
        </div>

        {stLoading ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            <LoadingSkeleton className="h-40" />
            <LoadingSkeleton className="h-40" />
            <LoadingSkeleton className="h-40" />
          </div>
        ) : stError ? (
          <ErrorState title="Stations Unavailable" message={stError} onRetry={retryStations} />
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {stations.slice(0, 6).map((station) => {
              const meta = getAqiMeta(station.aqi);
              return (
                <button
                  key={station.stationId}
                  type="button"
                  onClick={() => setSelectedStationModal(station)}
                  className="text-left glass-panel rounded-2xl p-5 hover:border-[#397FA8]/45 transition group space-y-3"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-bold text-[#183448] group-hover:text-[#183448] transition">
                        {station.name}
                      </h3>
                      <p className="text-xs text-[#718493] flex items-center gap-1 mt-0.5">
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

                  <div className="grid grid-cols-2 gap-2 text-xs">
                    <div className="rounded-lg bg-[#F7FAFC] px-2.5 py-1.5">
                      <span className="text-[#718493]">PM2.5: </span>
                      <span className="font-semibold text-[#183448]">
                        {station.pm25 !== null ? `${station.pm25}` : '—'}
                      </span>
                    </div>
                    <div className="rounded-lg bg-[#F7FAFC] px-2.5 py-1.5">
                      <span className="text-[#718493]">PM10: </span>
                      <span className="font-semibold text-[#183448]">
                        {station.pm10 !== null ? `${station.pm10}` : '—'}
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center justify-between pt-1">
                    <FreshnessBadge freshness={station.freshness} />
                    <span className="text-[11px] text-[#718493]">
                      {formatRelativeAge(station.lastObservedAt)}
                    </span>
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </div>

      {/* Station Detail Modal */}
      {selectedStationModal && (
        <div
          className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4"
          onClick={() => setSelectedStationModal(null)}
        >
          <div
            className="glass-panel-glow max-w-lg w-full rounded-3xl p-6 space-y-5"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-[11px] uppercase tracking-wider text-[#183448] font-semibold">
                  Station Telemetry Details
                </p>
                <h3 className="text-xl font-bold text-[#183448] mt-0.5">
                  {selectedStationModal.name}
                </h3>
                <p className="text-xs text-[#718493]">
                  {selectedStationModal.neighborhood}, {selectedStationModal.city} •{' '}
                  {selectedStationModal.distanceKm !== null
                    ? `${selectedStationModal.distanceKm} km away`
                    : 'Distance unavailable'}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedStationModal(null)}
                className="rounded-lg p-1.5 text-[#718493] hover:text-[#183448] hover:bg-[#EAF4FA]"
                aria-label="Close station details"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="grid grid-cols-3 gap-3">
              <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3">
                <p className="text-[11px] text-[#718493]">AQI</p>
                <p className="text-2xl font-bold text-[#183448] mt-0.5">
                  {selectedStationModal.aqi ?? '—'}
                </p>
              </div>
              <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3">
                <p className="text-[11px] text-[#718493]">PM2.5</p>
                <p className="text-xl font-bold text-[#183448] mt-0.5">
                  {selectedStationModal.pm25 !== null ? `${selectedStationModal.pm25}` : '—'}
                </p>
              </div>
              <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3">
                <p className="text-[11px] text-[#718493]">PM10</p>
                <p className="text-xl font-bold text-[#183448] mt-0.5">
                  {selectedStationModal.pm10 !== null ? `${selectedStationModal.pm10}` : '—'}
                </p>
              </div>
            </div>

            <div className="space-y-2 text-xs text-[#183448] rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-4">
              <div className="flex justify-between">
                <span className="text-[#718493]">Data Freshness</span>
                <FreshnessBadge freshness={selectedStationModal.freshness} />
              </div>
              <div className="flex justify-between">
                <span className="text-[#718493]">Last Observation</span>
                <span>{formatTimestamp(selectedStationModal.lastObservedAt)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#718493]">Sensor Status</span>
                <span className="capitalize">{selectedStationModal.sensorStatus}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#718493]">Coordinates</span>
                <span className="font-mono">
                  {selectedStationModal.latitude !== null && selectedStationModal.longitude !== null
                    ? `${selectedStationModal.latitude.toFixed(4)}, ${selectedStationModal.longitude.toFixed(4)}`
                    : 'Unavailable'}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#718493]">Source</span>
                <span>{selectedStationModal.source}</span>
              </div>
            </div>

            <div className="flex items-center justify-end gap-3">
              <button
                type="button"
                onClick={() => {
                  setSelectedLocationId(selectedStationModal.locationId);
                  setSelectedStationModal(null);
                }}
                className="rounded-xl bg-[#397FA8] hover:bg-[#2F6D91] px-4 py-2 text-xs font-semibold text-white"
              >
                Focus This Location
              </button>
            </div>
          </div>
        </div>
      )}
    </motion.div>
  );
}
