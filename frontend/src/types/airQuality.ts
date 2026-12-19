import type { DataFreshness } from './station';

export type AqiCategory =
  | 'Better'
  | 'Moderate'
  | 'Poorer'
  | 'Very Poor'
  | 'Severe'
  | 'Unavailable';

export interface WeatherConditions {
  temperatureC: number | null;
  humidityPercent: number | null;
  windSpeedKmh: number | null;
  windDirection?: string | null;
  condition: string | null;
  observedAt: string | null;
  source: string;
}

export interface AirQualityObservation {
  locationId: string;
  locationName: string;
  stationId: string;
  stationName: string;
  aqi: number | null;
  previousAqi: number | null;
  pm25: number | null;
  pm10: number | null;
  no2?: number | null;
  o3?: number | null;
  observedAt: string | null;
  freshness: DataFreshness;
  source: string;
  trend: 'improving' | 'worsening' | 'stable' | 'insufficient_data';
  explanation: string;
  weather: WeatherConditions | null;
  isDemoData: boolean;
}

export interface HourlyForecastPoint {
  timestamp: string;
  hourLabel: string;
  aqi: number | null;
  pm25: number | null;
  pm10: number | null;
  windSpeedKmh?: number | null;
  isObserved?: boolean;
  confidence?: 'high' | 'moderate' | 'low';
}

export interface HistoricalTrendPoint {
  label: string;
  avgAqi: number;
  minAqi: number;
  maxAqi: number;
  avgPm25: number;
  avgPm10: number;
}
