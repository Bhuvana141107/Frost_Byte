import { motion } from 'framer-motion';
import { Clock, Info, SlidersHorizontal, Sparkles } from 'lucide-react';
import { useState } from 'react';
import { HourlyForecastChart } from '../components/charts/HourlyForecastChart';
import { ErrorState, LoadingSkeleton } from '../components/common/StateFeedback';
import { ClearAirRecommendationCard } from '../components/recommendations/ClearAirRecommendationCard';
import { useAppContext } from '../context/AppContext';
import { useRecommendations } from '../hooks/useRecommendations';
import type { ActivityType, PlanningPreference } from '../types/recommendation';
import { getAqiMeta } from '../utils/aqiUtils';

const HORIZON_OPTIONS = [6, 12, 24] as const;

export function ClearAirWindowPage() {
  const { selectedLocationId, preferences } = useAppContext();

  const [horizonHours, setHorizonHours] = useState<number>(24);
  const [durationHours, setDurationHours] = useState<number>(preferences.preferredDurationHours);
  const [activity, setActivity] = useState<ActivityType>(preferences.preferredActivity);
  const [planningPref, setPlanningPref] = useState<PlanningPreference>(
    preferences.planningPreference
  );
  const [showPm25, setShowPm25] = useState<boolean>(true);

  const { recommendation, hourlyForecast, loading, error, retry } = useRecommendations({
    locationId: selectedLocationId,
    hours: horizonHours,
    durationHours,
    activity,
    preference: planningPref,
  });

  // Also check full 24h availability so we don't mislead about unavailable horizons
  const { hourlyForecast: fullForecast } = useRecommendations({
    locationId: selectedLocationId,
    hours: 24,
    durationHours,
    activity,
    preference: planningPref,
  });

  const maxAvailableHours = fullForecast.length;

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.3 }}
      className="space-y-6"
    >
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <div className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-widest text-[#183448]">
            <Sparkles className="h-3.5 w-3.5" />
            Core Innovation
          </div>
          <h1 className="text-2xl sm:text-3xl font-bold text-[#183448] mt-0.5">
            Clear Air Window Prediction Engine
          </h1>
          <p className="text-xs sm:text-sm text-[#718493] mt-0.5">
            Identifies consecutive forecast intervals with relatively lower pollution—never
            relying on isolated single-hour dips.
          </p>
        </div>
      </div>

      {/* Engine Parameters Bar */}
      <div className="glass-panel rounded-2xl p-4 sm:p-5 space-y-4">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#183448]">
          <SlidersHorizontal className="h-4 w-4 text-[#183448]" />
          <span>Recommendation Parameters</span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {/* Forecast Range Selector */}
          <div className="space-y-1.5">
            <label className="block text-[11px] text-[#718493]">Forecast Horizon</label>
            <div className="flex rounded-xl bg-[#F7FAFC] p-1 border border-[#E3EBF0]">
              {HORIZON_OPTIONS.map((h) => {
                const isUnavailable = maxAvailableHours > 0 && h > maxAvailableHours && h !== 6;
                return (
                  <button
                    key={h}
                    type="button"
                    disabled={isUnavailable}
                    onClick={() => setHorizonHours(h)}
                    title={
                      isUnavailable
                        ? `Only ${maxAvailableHours}h of forecast data available`
                        : `Show next ${h} hours`
                    }
                    className={`flex-1 rounded-lg py-1.5 text-xs font-semibold transition ${
                      horizonHours === h
                        ? 'bg-[#397FA8] text-white'
                        : isUnavailable
                        ? 'text-slate-600 cursor-not-allowed'
                        : 'text-[#183448] hover:text-[#183448]'
                    }`}
                  >
                    Next {h}h
                  </button>
                );
              })}
            </div>
          </div>

          {/* Activity Duration */}
          <div className="space-y-1.5">
            <label htmlFor="caw-duration" className="block text-[11px] text-[#718493]">
              Activity Duration
            </label>
            <select
              id="caw-duration"
              value={durationHours}
              onChange={(e) => setDurationHours(Number(e.target.value))}
              className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] px-3 py-2 text-xs text-[#183448] focus:border-[#397FA8] focus:outline-none"
            >
              <option value={1}>1 hour window</option>
              <option value={2}>2 hours consecutive</option>
              <option value={3}>3 hours consecutive</option>
              <option value={4}>4 hours consecutive</option>
            </select>
          </div>

          {/* Activity Type */}
          <div className="space-y-1.5">
            <label htmlFor="caw-activity" className="block text-[11px] text-[#718493]">
              Planned Activity
            </label>
            <select
              id="caw-activity"
              value={activity}
              onChange={(e) => setActivity(e.target.value as ActivityType)}
              className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] px-3 py-2 text-xs text-[#183448] focus:border-[#397FA8] focus:outline-none"
            >
              <option value="walking">Walking</option>
              <option value="jogging">Jogging</option>
              <option value="cycling">Cycling</option>
              <option value="outdoor_exercise">Outdoor Exercise</option>
              <option value="outdoor_sports">Outdoor Sports</option>
            </select>
          </div>

          {/* Planning Preference */}
          <div className="space-y-1.5">
            <label htmlFor="caw-pref" className="block text-[11px] text-[#718493]">
              Sensitivity Mode
            </label>
            <select
              id="caw-pref"
              value={planningPref}
              onChange={(e) => setPlanningPref(e.target.value as PlanningPreference)}
              className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] px-3 py-2 text-xs text-[#183448] focus:border-[#397FA8] focus:outline-none"
            >
              <option value="general">General Outdoor Planning</option>
              <option value="sensitive_groups">Sensitive Groups Guidance</option>
              <option value="lowest_pollution">Prefer Lowest Pollution Periods</option>
            </select>
          </div>
        </div>
      </div>

      {/* Main Recommendation Panel */}
      {loading ? (
        <LoadingSkeleton className="h-56" />
      ) : error ? (
        <ErrorState title="Forecast Error" message={error} onRetry={retry} />
      ) : recommendation ? (
        <ClearAirRecommendationCard recommendation={recommendation} showCtaLink={false} />
      ) : null}

      {/* Interactive Hourly Forecast Chart */}
      <div className="glass-panel rounded-2xl p-5 sm:p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-[#183448]">
              Hourly Forecast Curve ({hourlyForecast.length}h available)
            </h2>
            <p className="text-xs text-[#718493]">
              Shaded green band indicates the recommended consecutive Clear Air Window; amber
              indicates alternative windows.
            </p>
          </div>

          <label className="inline-flex items-center gap-2 text-xs text-[#183448] cursor-pointer">
            <input
              type="checkbox"
              checked={showPm25}
              onChange={(e) => setShowPm25(e.target.checked)}
              className="rounded border-[#E3EBF0] bg-[#F7FAFC] text-[#183448]"
            />
            Show PM2.5 trend
          </label>
        </div>

        <HourlyForecastChart
          data={hourlyForecast}
          primaryWindow={recommendation?.primaryWindow}
          alternativeWindows={recommendation?.alternativeWindows}
          showPm25={showPm25}
          height={340}
        />

        <div className="flex items-start gap-2 rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] px-3.5 py-2.5 text-[11px] text-[#718493]">
          <Info className="h-4 w-4 text-[#183448] shrink-0 mt-0.5" />
          <span>
            Distinction Note: The initial data point reflects the latest available observation,
            while subsequent hourly points are model-projected forecasts subject to wind and
            winter inversion changes.
          </span>
        </div>
      </div>

      {/* Alternative Windows */}
      {recommendation && recommendation.alternativeWindows.length > 0 && (
        <div className="space-y-3">
          <h2 className="text-base font-bold text-[#183448]">Alternative Time Windows</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {recommendation.alternativeWindows.map((alt) => {
              const meta = getAqiMeta(alt.expectedAqi);
              return (
                <div
                  key={alt.id}
                  className="glass-panel rounded-2xl p-5 flex flex-col justify-between gap-3"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-1.5 text-xs text-[#718493]">
                        <Clock className="h-3.5 w-3.5 text-[#F2C94C]" />
                        <span>Alternative {alt.durationHours}h Window</span>
                      </div>
                      <p className="text-lg font-bold text-[#183448] mt-1">
                        {alt.startLabel} – {alt.endLabel}
                      </p>
                    </div>
                    <span
                      className={`rounded-xl border px-3 py-1 text-sm font-bold tabular-nums ${meta.bgClass} ${meta.textClass} ${meta.borderClass}`}
                    >
                      AQI {alt.expectedAqi}
                    </span>
                  </div>
                  <p className="text-xs text-[#183448]">{alt.reason}</p>
                  {alt.comparisonNote && (
                    <p className="text-[11px] font-medium text-[#183448]">{alt.comparisonNote}</p>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </motion.div>
  );
}
