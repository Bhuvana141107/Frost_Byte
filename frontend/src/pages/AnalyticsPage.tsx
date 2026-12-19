import { motion } from 'framer-motion';
import { BarChart3, Filter, TrendingDown, TrendingUp, Minus } from 'lucide-react';
import { useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { EmptyState, ErrorState, LoadingSkeleton } from '../components/common/StateFeedback';
import { useAppContext } from '../context/AppContext';
import { useAirQuality } from '../hooks/useAirQuality';
import { useRecommendations } from '../hooks/useRecommendations';
import { useStations } from '../hooks/useStations';

type PollutantKey = 'aqi' | 'pm25' | 'pm10';
type ChartType = 'area' | 'line' | 'bar';

export function AnalyticsPage() {
  const { selectedLocationId, setSelectedLocationId } = useAppContext();
  const { locations } = useStations();
  const [periodHours, setPeriodHours] = useState<6 | 12 | 24>(24);
  const [pollutant, setPollutant] = useState<PollutantKey>('aqi');
  const [chartType, setChartType] = useState<ChartType>('area');

  const {
    observation,
    historicalTrends,
    loading: obsLoading,
    error: obsError,
    retry: retryObs,
  } = useAirQuality(selectedLocationId);
  const { hourlyForecast, loading: fcLoading } = useRecommendations({
    locationId: selectedLocationId,
    hours: periodHours,
  });

  const pollutantLabel =
    pollutant === 'aqi' ? 'AQI' : pollutant === 'pm25' ? 'PM2.5 (µg/m³)' : 'PM10 (µg/m³)';

  const renderTrendBadge = () => {
    if (!observation) return null;
    if (observation.trend === 'improving') {
      return (
        <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#6EAA91]">
          <TrendingDown className="h-4 w-4" /> Decreasing Pollution Trend
        </span>
      );
    }
    if (observation.trend === 'worsening') {
      return (
        <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#F2994A]">
          <TrendingUp className="h-4 w-4" /> Increasing Pollution Trend
        </span>
      );
    }
    if (observation.trend === 'stable') {
      return (
        <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#183448]">
          <Minus className="h-4 w-4" /> Stable Trend
        </span>
      );
    }
    return (
      <span className="text-xs text-[#718493]">Insufficient prior data for trend</span>
    );
  };

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.3 }}
      className="space-y-6"
    >
      <div>
        <h1 className="text-2xl sm:text-3xl font-bold text-[#183448]">Air Quality Analytics</h1>
        <p className="text-xs sm:text-sm text-[#718493] mt-0.5">
          Hourly pollutant curves, historical daily patterns (when available), and trend insights.
        </p>
      </div>

      {/* Filters */}
      <div className="glass-panel rounded-2xl p-4 sm:p-5 space-y-3">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#183448]">
          <Filter className="h-4 w-4 text-[#183448]" />
          <span>Analytics Filters</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <div>
            <label htmlFor="an-loc" className="block text-[11px] text-[#718493] mb-1">
              Location
            </label>
            <select
              id="an-loc"
              value={selectedLocationId}
              onChange={(e) => setSelectedLocationId(e.target.value)}
              className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] px-3 py-2 text-xs text-[#183448]"
            >
              {locations.map((l) => (
                <option key={l.locationId} value={l.locationId}>
                  {l.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="an-period" className="block text-[11px] text-[#718493] mb-1">
              Hourly Horizon
            </label>
            <select
              id="an-period"
              value={periodHours}
              onChange={(e) => setPeriodHours(Number(e.target.value) as 6 | 12 | 24)}
              className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] px-3 py-2 text-xs text-[#183448]"
            >
              <option value={6}>Next 6 Hours</option>
              <option value={12}>Next 12 Hours</option>
              <option value={24}>Next 24 Hours</option>
            </select>
          </div>

          <div>
            <label htmlFor="an-pol" className="block text-[11px] text-[#718493] mb-1">
              Pollutant Metric
            </label>
            <select
              id="an-pol"
              value={pollutant}
              onChange={(e) => setPollutant(e.target.value as PollutantKey)}
              className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] px-3 py-2 text-xs text-[#183448]"
            >
              <option value="aqi">AQI Index</option>
              <option value="pm25">PM2.5 (µg/m³)</option>
              <option value="pm10">PM10 (µg/m³)</option>
            </select>
          </div>

          <div>
            <label htmlFor="an-type" className="block text-[11px] text-[#718493] mb-1">
              Chart Type
            </label>
            <select
              id="an-type"
              value={chartType}
              onChange={(e) => setChartType(e.target.value as ChartType)}
              className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] px-3 py-2 text-xs text-[#183448]"
            >
              <option value="area">Area Chart</option>
              <option value="line">Line Chart</option>
              <option value="bar">Bar Chart</option>
            </select>
          </div>
        </div>
      </div>

      {/* Pollution Insights Summary */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="glass-panel rounded-2xl p-5 space-y-1.5">
          <p className="text-[11px] uppercase tracking-wider text-[#718493]">Current Trend</p>
          <div>{renderTrendBadge()}</div>
        </div>
        <div className="glass-panel rounded-2xl p-5 space-y-1.5">
          <p className="text-[11px] uppercase tracking-wider text-[#718493]">
            Hourly Forecast Points
          </p>
          <p className="text-lg font-bold text-[#183448] tabular-nums">
            {hourlyForecast.length} hours available
          </p>
        </div>
        <div className="glass-panel rounded-2xl p-5 space-y-1.5">
          <p className="text-[11px] uppercase tracking-wider text-[#718493]">
            Historical Archive
          </p>
          <p className="text-lg font-bold text-[#183448] tabular-nums">
            {historicalTrends.length > 0 ? `${historicalTrends.length}-day sample` : 'Unavailable'}
          </p>
        </div>
      </div>

      {/* Hourly Pollution Trend Chart */}
      <div className="glass-panel rounded-2xl p-5 sm:p-6 space-y-4">
        <div className="flex items-center gap-2">
          <BarChart3 className="h-4 w-4 text-[#183448]" />
          <h2 className="text-base font-bold text-[#183448]">
            Hourly {pollutantLabel} Trend
          </h2>
        </div>

        {fcLoading ? (
          <LoadingSkeleton className="h-72" />
        ) : hourlyForecast.length === 0 ? (
          <EmptyState
            title="No Hourly Data"
            description="No hourly forecast records are available for this location."
          />
        ) : (
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              {chartType === 'area' ? (
                <AreaChart data={hourlyForecast} margin={{ top: 10, right: 12, left: -16, bottom: 0 }}>
                  <defs>
                    <linearGradient id="anGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#397FA8" stopOpacity={0.35} />
                      <stop offset="95%" stopColor="#397FA8" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E3EBF0" vertical={false} />
                  <XAxis dataKey="hourLabel" stroke="#718493" tick={{ fontSize: 11, fill: '#718493' }} />
                  <YAxis stroke="#718493" tick={{ fontSize: 11, fill: '#718493' }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#FFFFFF', color: '#397FA8',
                      borderColor: '#E3EBF0',
                      borderRadius: '12px',
                      fontSize: '12px',
                    }}
                  />
                  <Area type="monotone" dataKey={pollutant} stroke="#397FA8" strokeWidth={2.2} fill="url(#anGrad)" />
                </AreaChart>
              ) : chartType === 'line' ? (
                <LineChart data={hourlyForecast} margin={{ top: 10, right: 12, left: -16, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E3EBF0" vertical={false} />
                  <XAxis dataKey="hourLabel" stroke="#718493" tick={{ fontSize: 11, fill: '#718493' }} />
                  <YAxis stroke="#718493" tick={{ fontSize: 11, fill: '#718493' }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#FFFFFF', color: '#397FA8',
                      borderColor: '#E3EBF0',
                      borderRadius: '12px',
                      fontSize: '12px',
                    }}
                  />
                  <Line type="monotone" dataKey={pollutant} stroke="#397FA8" strokeWidth={2.5} dot={{ r: 3 }} />
                </LineChart>
              ) : (
                <BarChart data={hourlyForecast} margin={{ top: 10, right: 12, left: -16, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E3EBF0" vertical={false} />
                  <XAxis dataKey="hourLabel" stroke="#718493" tick={{ fontSize: 11, fill: '#718493' }} />
                  <YAxis stroke="#718493" tick={{ fontSize: 11, fill: '#718493' }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#FFFFFF', color: '#397FA8',
                      borderColor: '#E3EBF0',
                      borderRadius: '12px',
                      fontSize: '12px',
                    }}
                  />
                  <Bar dataKey={pollutant} fill="#397FA8" radius={[4, 4, 0, 0]} />
                </BarChart>
              )}
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {/* Historical Analysis (Only rendered when historical data exists) */}
      <div className="glass-panel rounded-2xl p-5 sm:p-6 space-y-4">
        <div>
          <h2 className="text-base font-bold text-[#183448]">Weekly Historical Pattern</h2>
          <p className="text-xs text-[#718493]">
            Displayed only when historical archive records are available for the selected location.
          </p>
        </div>

        {obsLoading ? (
          <LoadingSkeleton className="h-64" />
        ) : obsError ? (
          <ErrorState message={obsError} onRetry={retryObs} />
        ) : historicalTrends.length === 0 ? (
          <EmptyState
            title="No Historical Data Available"
            description="Historical daily archives are not available for this location. No values have been fabricated."
          />
        ) : (
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={historicalTrends} margin={{ top: 10, right: 12, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E3EBF0" vertical={false} />
                <XAxis dataKey="label" stroke="#718493" tick={{ fontSize: 11, fill: '#CBD5E1' }} />
                <YAxis stroke="#718493" tick={{ fontSize: 11, fill: '#718493' }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#FFFFFF', color: '#397FA8',
                    borderColor: '#E3EBF0',
                    borderRadius: '12px',
                    fontSize: '12px',
                  }}
                />
                <Bar dataKey="minAqi" name="Min AQI" fill="#6EAA91" radius={[4, 4, 0, 0]} />
                <Bar dataKey="avgAqi" name="Avg AQI" fill="#397FA8" radius={[4, 4, 0, 0]} />
                <Bar dataKey="maxAqi" name="Max AQI" fill="#F2994A" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </motion.div>
  );
}
