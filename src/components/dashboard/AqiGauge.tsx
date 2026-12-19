import { motion } from 'framer-motion';
import { Clock, Database, Gauge } from 'lucide-react';
import type { AirQualityObservation } from '../../types/airQuality';
import { getAqiMeta } from '../../utils/aqiUtils';
import { formatRelativeAge, formatTimestamp } from '../../utils/dateUtils';
import { FreshnessBadge } from '../common/FreshnessBadge';

interface AqiGaugeProps {
  observation: AirQualityObservation;
  size?: 'md' | 'lg';
}

export function AqiGauge({ observation, size = 'lg' }: AqiGaugeProps) {
  const meta = getAqiMeta(observation.aqi);
  const aqiValue = observation.aqi ?? 0;
  const clamped = Math.min(250, Math.max(0, aqiValue));
  const progressRatio = observation.aqi === null ? 0 : clamped / 250;

  const radius = size === 'lg' ? 78 : 58;
  const strokeWidth = size === 'lg' ? 12 : 9;
  const circumference = 2 * Math.PI * radius;
  // Use 260-degree arc
  const arcLength = circumference * 0.72;
  const dashOffset = arcLength * (1 - progressRatio);
  const svgSize = (radius + strokeWidth) * 2;

  return (
    <div className="glass-panel rounded-2xl p-6 flex flex-col justify-between h-full">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
        <div className="flex items-center gap-2">
          <Gauge className="h-4 w-4 text-[#183448]" />
          <h2 className="text-sm font-semibold uppercase tracking-wider text-[#183448]">
            Current Air Quality
          </h2>
        </div>
        <FreshnessBadge freshness={observation.freshness} />
      </div>

      <div className="flex flex-col sm:flex-row items-center gap-6 my-auto">
        <div className="relative flex items-center justify-center shrink-0">
          <svg
            width={svgSize}
            height={svgSize}
            viewBox={`0 0 ${svgSize} ${svgSize}`}
            className="rotate-[140deg]"
            aria-label={`AQI Gauge showing ${observation.aqi ?? 'Unavailable'}`}
          >
            {/* Background track */}
            <circle
              cx={svgSize / 2}
              cy={svgSize / 2}
              r={radius}
              fill="none"
              stroke="rgba(148, 163, 184, 0.14)"
              strokeWidth={strokeWidth}
              strokeDasharray={`${arcLength} ${circumference}`}
              strokeLinecap="round"
            />
            {/* Animated progress */}
            <motion.circle
              cx={svgSize / 2}
              cy={svgSize / 2}
              r={radius}
              fill="none"
              stroke={meta.color}
              strokeWidth={strokeWidth}
              strokeDasharray={`${arcLength} ${circumference}`}
              initial={{ strokeDashoffset: arcLength }}
              animate={{ strokeDashoffset: dashOffset }}
              transition={{ duration: 0.9, ease: 'easeOut' }}
              strokeLinecap="round"
              style={{
                filter: `drop-shadow(0 0 10px ${meta.color}55)`,
              }}
            />
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
            <span className="text-[11px] uppercase tracking-widest text-[#718493]">
              {observation.isDemoData ? 'Sample AQI' : 'AQI'}
            </span>
            <span className="text-4xl sm:text-5xl font-bold tabular-nums text-[#183448] mt-0.5">
              {observation.aqi ?? '—'}
            </span>
            <span
              className={`mt-1.5 inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${meta.bgClass} ${meta.textClass} ${meta.borderClass}`}
            >
              {meta.category}
            </span>
          </div>
        </div>

        <div className="flex-1 w-full space-y-3">
          <div>
            <p className="text-xs text-[#718493]">Monitoring Station</p>
            <p className="text-sm font-semibold text-[#183448]">{observation.stationName}</p>
            <p className="text-xs text-[#183448] mt-1 leading-relaxed">{meta.description}</p>
          </div>

          <div className="grid grid-cols-2 gap-3 pt-1">
            <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3">
              <p className="text-[11px] text-[#718493]">PM2.5</p>
              <p className="text-lg font-bold tabular-nums text-[#183448] mt-0.5">
                {observation.pm25 !== null ? `${observation.pm25}` : '—'}
                <span className="text-xs font-normal text-[#718493] ml-1">µg/m³</span>
              </p>
            </div>
            <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3">
              <p className="text-[11px] text-[#718493]">PM10</p>
              <p className="text-lg font-bold tabular-nums text-[#183448] mt-0.5">
                {observation.pm10 !== null ? `${observation.pm10}` : '—'}
                <span className="text-xs font-normal text-[#718493] ml-1">µg/m³</span>
              </p>
            </div>
          </div>
        </div>
      </div>

      <div className="mt-5 pt-3.5 border-t border-[#E3EBF0] flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#718493]">
        <span className="inline-flex items-center gap-1.5">
          <Clock className="h-3.5 w-3.5 text-[#183448]" />
          Observed: {formatTimestamp(observation.observedAt)} ({formatRelativeAge(observation.observedAt)})
        </span>
        <span className="inline-flex items-center gap-1.5">
          <Database className="h-3.5 w-3.5 text-[#397FA8]" />
          {observation.source}
        </span>
      </div>
    </div>
  );
}
