import { motion } from 'framer-motion';
import {
  AlertTriangle,
  ArrowRight,
  Clock,
  ShieldAlert,
  Sparkles,
  TrendingDown,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import type { ClearAirRecommendation } from '../../types/recommendation';
import { getAqiMeta } from '../../utils/aqiUtils';
import { formatTimestamp } from '../../utils/dateUtils';

interface ClearAirRecommendationCardProps {
  recommendation: ClearAirRecommendation;
  showCtaLink?: boolean;
}

export function ClearAirRecommendationCard({
  recommendation,
  showCtaLink = true,
}: ClearAirRecommendationCardProps) {
  const { primaryWindow, alternativeWindows, lowestPointInterval } = recommendation;
  const primaryAqiMeta = getAqiMeta(primaryWindow?.expectedAqi ?? null);

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="glass-panel-glow rounded-2xl border-l-4 border-l-[#397FA8] p-6 relative overflow-hidden"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4 pb-3 border-b border-[#E3EBF0]">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#EAF4FA] border border-[#E3EBF0] text-[#183448]">
            <Sparkles className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-xs font-semibold uppercase tracking-[0.14em] text-[#183448]">
              Clear Air Window Recommendation
            </h2>
            <p className="text-xs text-[#718493]">
              {recommendation.locationName} •{' '}
              {recommendation.isDemoData ? 'DEMO DATA Forecast' : 'AWS Forecast Engine'}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[#E3EBF0] bg-[#F7FAFC] px-3 py-1 text-xs text-[#183448]">
            Confidence:{' '}
            <strong className="text-[#183448] font-semibold">{recommendation.confidence}</strong>
          </span>
        </div>
      </div>

      {!recommendation.hasSufficientData || !primaryWindow ? (
        <div className="rounded-xl border border-amber-400/30 bg-amber-400/10 p-5 space-y-2">
          <div className="flex items-center gap-2 text-amber-700 font-semibold text-sm">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>Insufficient Forecast Data</span>
          </div>
          <p className="text-sm text-amber-900">
            {recommendation.insufficientDataMessage ||
              'Not enough forecast information to generate a reliable recommendation.'}
          </p>
          <p className="text-xs text-amber-800">{recommendation.confidenceReason}</p>
        </div>
      ) : (
        <div className="space-y-5">
          {/* Primary Window */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-center">
            <div className="lg:col-span-7 space-y-2">
              <p className="text-xs font-medium text-[#397FA8] uppercase tracking-wider">
                Your Better Air Window
              </p>
              <div className="text-2xl sm:text-3xl font-bold text-[#183448] tracking-tight">
                {primaryWindow.startLabel} – {primaryWindow.endLabel}
              </div>
              <p className="text-sm text-[#183448] leading-relaxed">
                {primaryWindow.reason}
              </p>
            </div>

            <div className="lg:col-span-5 grid grid-cols-2 gap-3">
              <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3.5">
                <p className="text-[11px] text-[#718493]">Expected Forecast AQI</p>
                <div className="flex items-baseline gap-2 mt-1">
                  <span className="text-2xl font-bold tabular-nums text-[#183448]">
                    {primaryWindow.expectedAqi}
                  </span>
                  <span className={`text-xs font-semibold ${primaryAqiMeta.textClass}`}>
                    {primaryAqiMeta.category}
                  </span>
                </div>
              </div>
              <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3.5">
                <p className="text-[11px] text-[#718493]">Expected PM2.5</p>
                <div className="text-2xl font-bold tabular-nums text-[#183448] mt-1">
                  {primaryWindow.expectedPm25 !== null ? primaryWindow.expectedPm25 : '—'}
                  <span className="text-xs font-normal text-[#718493] ml-1">µg/m³</span>
                </div>
              </div>
            </div>
          </div>

          {/* Secondary metrics & Alternatives */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-1">
            {lowestPointInterval && (
              <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3.5">
                <div className="flex items-center gap-1.5 text-[11px] text-[#718493]">
                  <TrendingDown className="h-3.5 w-3.5 text-[#6EAA91]" />
                  <span>Lowest Forecast Hour</span>
                </div>
                <p className="text-sm font-semibold text-[#183448] mt-1">
                  {lowestPointInterval.timeLabel} (AQI {lowestPointInterval.expectedAqi})
                </p>
              </div>
            )}

            <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3.5">
              <p className="text-[11px] text-[#718493]">Forecast Data Availability</p>
              <p className="text-sm font-semibold text-[#183448] mt-1">
                {recommendation.availableForecastHours}h horizon ({recommendation.dataCompletenessPercent}% complete)
              </p>
            </div>

            <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3.5">
              <p className="text-[11px] text-[#718493]">Alternative Windows</p>
              {alternativeWindows.length > 0 ? (
                <p className="text-sm font-semibold text-[#183448] mt-1">
                  {alternativeWindows[0].startLabel} – {alternativeWindows[0].endLabel} (AQI{' '}
                  {alternativeWindows[0].expectedAqi})
                </p>
              ) : (
                <p className="text-xs text-[#718493] mt-1">No non-overlapping alternatives</p>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Uncertainty & Footer */}
      <div className="mt-5 pt-4 border-t border-[#E3EBF0] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-start gap-2 text-[11px] text-[#718493] max-w-2xl">
          <ShieldAlert className="h-4 w-4 text-[#183448] shrink-0 mt-0.5" />
          <span>{recommendation.uncertaintyNotice}</span>
        </div>

        <div className="flex items-center gap-4 shrink-0">
          <span className="inline-flex items-center gap-1 text-[11px] text-[#718493]">
            <Clock className="h-3 w-3" />
            Updated {formatTimestamp(recommendation.lastForecastUpdate)}
          </span>
          {showCtaLink && (
            <Link
              to="/dashboard/clear-air-window"
              className="inline-flex items-center gap-1 text-xs font-semibold text-[#183448] hover:text-[#183448] transition"
            >
              <span>Explore Forecast</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          )}
        </div>
      </div>
    </motion.div>
  );
}
