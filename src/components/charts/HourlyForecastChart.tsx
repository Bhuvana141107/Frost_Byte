import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { HourlyForecastPoint } from '../../types/airQuality';
import type { RecommendedInterval } from '../../types/recommendation';
import { getAqiMeta } from '../../utils/aqiUtils';

interface HourlyForecastChartProps {
  data: HourlyForecastPoint[];
  primaryWindow?: RecommendedInterval | null;
  alternativeWindows?: RecommendedInterval[];
  showPm25?: boolean;
  height?: number;
}

interface CustomTooltipProps {
  active?: boolean;
  payload?: Array<{ payload: HourlyForecastPoint }>;
}

function ForecastTooltip({ active, payload }: CustomTooltipProps) {
  if (!active || !payload || !payload.length) return null;
  const pt = payload[0].payload;
  const meta = getAqiMeta(pt.aqi);

  return (
    <div className="rounded-xl border border-[#E3EBF0] bg-white/95 px-3.5 py-2.5 shadow-xl text-xs space-y-1.5 backdrop-blur-md">
      <div className="flex items-center justify-between gap-4">
        <span className="font-semibold text-[#183448]">{pt.hourLabel}</span>
        <span className="text-[10px] uppercase tracking-wider text-[#718493]">
          {pt.isObserved ? 'Observed' : 'Forecast'}
        </span>
      </div>
      <div className="flex items-center gap-2">
        <span
          className="h-2 w-2 rounded-full"
          style={{ backgroundColor: meta.color }}
        />
        <span className="text-[#183448]">AQI:</span>
        <span className="font-bold text-[#183448] tabular-nums">{pt.aqi ?? '—'}</span>
        <span className={`text-[11px] font-medium ${meta.textClass}`}>({meta.category})</span>
      </div>
      {pt.pm25 !== null && (
        <div className="text-[#183448] flex items-center justify-between gap-4">
          <span>PM2.5:</span>
          <span className="font-semibold text-[#183448] tabular-nums">{pt.pm25} µg/m³</span>
        </div>
      )}
      {pt.windSpeedKmh !== undefined && pt.windSpeedKmh !== null && (
        <div className="text-[#718493] flex items-center justify-between gap-4">
          <span>Wind:</span>
          <span className="tabular-nums">{pt.windSpeedKmh} km/h</span>
        </div>
      )}
    </div>
  );
}

export function HourlyForecastChart({
  data,
  primaryWindow,
  alternativeWindows = [],
  showPm25 = true,
  height = 320,
}: HourlyForecastChartProps) {
  if (!data || data.length === 0) {
    return (
      <div
        className="flex items-center justify-center rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] text-xs text-[#718493]"
        style={{ height }}
      >
        No hourly forecast points available.
      </div>
    );
  }

  // Match window start/end labels to chart x-axis categories
  const findWindowRange = (win: RecommendedInterval) => {
    const startIdx = data.findIndex((d) => d.timestamp === win.startTime);
    if (startIdx === -1) return null;
    const endIdx = Math.min(data.length - 1, startIdx + win.durationHours - 1);
    return {
      x1: data[startIdx].hourLabel,
      x2: data[endIdx].hourLabel,
    };
  };

  const primaryRange = primaryWindow ? findWindowRange(primaryWindow) : null;
  const altRanges = alternativeWindows
    .map(findWindowRange)
    .filter((r): r is { x1: string; x2: string } => r !== null);

  return (
    <div className="w-full" style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 14, right: 12, left: -16, bottom: 4 }}>
          <defs>
            <linearGradient id="aqiAreaGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#397FA8" stopOpacity={0.18} />
              <stop offset="95%" stopColor="#397FA8" stopOpacity={0.01} />
            </linearGradient>
          </defs>

          <CartesianGrid strokeDasharray="3 3" stroke="#E3EBF0" vertical={false} />
          <XAxis
            dataKey="hourLabel"
            stroke="#718493"
            tick={{ fontSize: 11, fill: '#718493' }}
            tickLine={false}
            axisLine={{ stroke: '#E3EBF0' }}
            minTickGap={20}
          />
          <YAxis
            yAxisId="left"
            stroke="#718493"
            tick={{ fontSize: 11, fill: '#718493' }}
            tickLine={false}
            axisLine={false}
          />
          {showPm25 && (
            <YAxis
              yAxisId="right"
              orientation="right"
              stroke="#6EAA91"
              tick={{ fontSize: 10, fill: '#718493' }}
              tickLine={false}
              axisLine={false}
              hide
            />
          )}
          <Tooltip content={<ForecastTooltip />} />

          {altRanges.map((range, idx) => (
            <ReferenceArea
              key={`alt-range-${idx}`}
              yAxisId="left"
              x1={range.x1}
              x2={range.x2}
              fill="#B9DFEA"
              fillOpacity={0.18}
              stroke="#397FA8"
              strokeOpacity={0.25}
              strokeDasharray="3 3"
            />
          ))}

          {primaryRange && (
            <ReferenceArea
              yAxisId="left"
              x1={primaryRange.x1}
              x2={primaryRange.x2}
              fill="#6EAA91"
              fillOpacity={0.14}
              stroke="#6EAA91"
              strokeOpacity={0.45}
              label={{
                value: 'Clear Air Window',
                position: 'insideTop',
                fill: '#3D7A62',
                fontSize: 11,
                fontWeight: 600,
              }}
            />
          )}

          <Area
            yAxisId="left"
            type="monotone"
            dataKey="aqi"
            name="Forecast AQI"
            stroke="#397FA8"
            strokeWidth={2.25}
            fill="url(#aqiAreaGrad)"
            activeDot={{ r: 5, fill: '#397FA8', stroke: '#FFFFFF', strokeWidth: 2 }}
            animationDuration={750}
          />

          {showPm25 && (
            <Line
              yAxisId="right"
              type="monotone"
              dataKey="pm25"
              name="PM2.5 (µg/m³)"
              stroke="#6EAA91"
              strokeWidth={1.75}
              strokeDasharray="4 4"
              dot={false}
              animationDuration={850}
            />
          )}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
