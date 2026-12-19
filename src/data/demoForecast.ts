import type { HistoricalTrendPoint, HourlyForecastPoint } from '../types/airQuality';

function buildHourlyForecast(
  baseCurve: number[],
  pm25Factor: number,
  pm10Factor: number
): HourlyForecastPoint[] {
  const start = new Date();
  start.setMinutes(0, 0, 0);

  return baseCurve.map((aqi, idx) => {
    const dt = new Date(start.getTime() + idx * 3600000);
    const hourLabel = dt.toLocaleTimeString(undefined, {
      hour: 'numeric',
      minute: '2-digit',
    });
    const confidence = idx < 8 ? 'high' : idx < 16 ? 'moderate' : 'low';
    return {
      timestamp: dt.toISOString(),
      hourLabel,
      aqi,
      pm25: Math.round(aqi * pm25Factor * 10) / 10,
      pm10: Math.round(aqi * pm10Factor * 10) / 10,
      windSpeedKmh: Math.max(3, Math.round(18 - aqi * 0.08 + (idx % 4))),
      isObserved: idx === 0,
      confidence,
    };
  });
}

// Distinct 24-hour curves per location so each location produces different Clear Air Windows
export const DEMO_FORECASTS: Record<string, HourlyForecastPoint[]> = {
  'loc-northridge': buildHourlyForecast(
    [94, 88, 76, 68, 62, 59, 64, 72, 84, 96, 108, 118, 124, 120, 112, 104, 95, 86, 78, 71, 66, 64, 69, 77],
    0.34,
    0.58
  ),
  'loc-harborfront': buildHourlyForecast(
    [46, 44, 41, 39, 37, 40, 45, 52, 58, 62, 65, 63, 59, 54, 49, 44, 41, 38, 36, 37, 40, 43, 45, 48],
    0.26,
    0.47
  ),
  'loc-cedarwood': buildHourlyForecast(
    [38, 36, 35, 33, 32, 34, 37, 41, 46, 51, 54, 52, 48, 44, 40, 37, 35, 33, 32, 34, 36, 38, 40, 41],
    0.24,
    0.45
  ),
  'loc-civic': buildHourlyForecast(
    [118, 114, 106, 98, 92, 89, 95, 108, 122, 134, 140, 136, 128, 119, 109, 101, 94, 88, 84, 82, 85, 91, 98, 105],
    0.36,
    0.61
  ),
  // Pinecrest has only 4 hours of valid forecast data to demonstrate limited/insufficient longer horizon
  'loc-pinecrest': buildHourlyForecast([156, 152, 148, 145], 0.41, 0.63),
};

export const DEMO_HISTORICAL_TRENDS: Record<string, HistoricalTrendPoint[]> = {
  'loc-northridge': [
    { label: 'Mon', avgAqi: 82, minAqi: 54, maxAqi: 112, avgPm25: 27.4, avgPm10: 46.2 },
    { label: 'Tue', avgAqi: 91, minAqi: 61, maxAqi: 124, avgPm25: 30.8, avgPm10: 51.0 },
    { label: 'Wed', avgAqi: 105, minAqi: 72, maxAqi: 138, avgPm25: 36.2, avgPm10: 59.4 },
    { label: 'Thu', avgAqi: 98, minAqi: 64, maxAqi: 129, avgPm25: 33.1, avgPm10: 54.8 },
    { label: 'Fri', avgAqi: 87, minAqi: 58, maxAqi: 116, avgPm25: 29.0, avgPm10: 48.5 },
    { label: 'Sat', avgAqi: 74, minAqi: 49, maxAqi: 98, avgPm25: 24.3, avgPm10: 41.0 },
    { label: 'Sun', avgAqi: 79, minAqi: 52, maxAqi: 104, avgPm25: 26.1, avgPm10: 43.7 },
  ],
  'loc-harborfront': [
    { label: 'Mon', avgAqi: 48, minAqi: 34, maxAqi: 64, avgPm25: 12.1, avgPm10: 22.4 },
    { label: 'Tue', avgAqi: 52, minAqi: 38, maxAqi: 69, avgPm25: 13.4, avgPm10: 24.9 },
    { label: 'Wed', avgAqi: 57, minAqi: 41, maxAqi: 74, avgPm25: 15.0, avgPm10: 27.3 },
    { label: 'Thu', avgAqi: 49, minAqi: 35, maxAqi: 63, avgPm25: 12.5, avgPm10: 23.1 },
    { label: 'Fri', avgAqi: 44, minAqi: 32, maxAqi: 58, avgPm25: 10.9, avgPm10: 20.5 },
    { label: 'Sat', avgAqi: 41, minAqi: 29, maxAqi: 53, avgPm25: 9.8, avgPm10: 18.7 },
    { label: 'Sun', avgAqi: 45, minAqi: 33, maxAqi: 59, avgPm25: 11.1, avgPm10: 21.2 },
  ],
  'loc-cedarwood': [
    { label: 'Mon', avgAqi: 39, minAqi: 28, maxAqi: 52, avgPm25: 9.2, avgPm10: 17.8 },
    { label: 'Tue', avgAqi: 42, minAqi: 30, maxAqi: 55, avgPm25: 10.1, avgPm10: 19.2 },
    { label: 'Wed', avgAqi: 45, minAqi: 33, maxAqi: 58, avgPm25: 11.0, avgPm10: 20.6 },
    { label: 'Thu', avgAqi: 40, minAqi: 29, maxAqi: 51, avgPm25: 9.5, avgPm10: 18.1 },
    { label: 'Fri', avgAqi: 36, minAqi: 27, maxAqi: 48, avgPm25: 8.4, avgPm10: 16.5 },
    { label: 'Sat', avgAqi: 34, minAqi: 25, maxAqi: 45, avgPm25: 7.9, avgPm10: 15.2 },
    { label: 'Sun', avgAqi: 37, minAqi: 28, maxAqi: 49, avgPm25: 8.7, avgPm10: 17.0 },
  ],
  'loc-civic': [
    { label: 'Mon', avgAqi: 109, minAqi: 78, maxAqi: 142, avgPm25: 39.2, avgPm10: 65.4 },
    { label: 'Tue', avgAqi: 116, minAqi: 84, maxAqi: 149, avgPm25: 41.8, avgPm10: 69.1 },
    { label: 'Wed', avgAqi: 124, minAqi: 91, maxAqi: 158, avgPm25: 45.0, avgPm10: 74.2 },
    { label: 'Thu', avgAqi: 119, minAqi: 86, maxAqi: 151, avgPm25: 42.9, avgPm10: 71.0 },
    { label: 'Fri', avgAqi: 112, minAqi: 80, maxAqi: 144, avgPm25: 40.1, avgPm10: 66.8 },
    { label: 'Sat', avgAqi: 92, minAqi: 66, maxAqi: 118, avgPm25: 32.4, avgPm10: 54.5 },
    { label: 'Sun', avgAqi: 96, minAqi: 70, maxAqi: 122, avgPm25: 34.0, avgPm10: 57.1 },
  ],
  // Pinecrest has no historical data in demo to show honest empty historical state
  'loc-pinecrest': [],
};
