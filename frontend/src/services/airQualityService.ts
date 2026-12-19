import { DEMO_NOTIFICATIONS, DEMO_OBSERVATIONS } from '../data/demoAirQuality';
import { DEMO_HISTORICAL_TRENDS } from '../data/demoForecast';
import type { AirQualityObservation, HistoricalTrendPoint } from '../types/airQuality';
import type { AppNotification } from '../types/user';
import { apiGet } from './apiClient';
import { isDemoMode } from './awsConfig';

export interface AirQualityResponse {
  observation: AirQualityObservation | null;
  historicalTrends: HistoricalTrendPoint[];
  notifications: AppNotification[];
  isDemoData: boolean;
}

export async function fetchAirQuality(params: {
  locationId?: string;
  stationId?: string;
  latitude?: number;
  longitude?: number;
}): Promise<AirQualityResponse> {
  if (isDemoMode()) {
    await new Promise((r) => setTimeout(r, 200));
    const key = params.locationId ?? 'loc-northridge';
    const observation = DEMO_OBSERVATIONS[key] ?? DEMO_OBSERVATIONS['loc-northridge'] ?? null;
    const historicalTrends = DEMO_HISTORICAL_TRENDS[key] ?? [];
    return {
      observation,
      historicalTrends,
      notifications: DEMO_NOTIFICATIONS,
      isDemoData: true,
    };
  }

  const data = await apiGet<{
    observation: AirQualityObservation | null;
    historicalTrends?: HistoricalTrendPoint[];
    notifications?: AppNotification[];
  }>('/air-quality', params);

  const observation = data.observation
    ? { ...data.observation, isDemoData: data.observation.isDemoData ?? false }
    : null;
  const demoFlag = observation?.isDemoData ?? false;
  return {
    observation,
    historicalTrends: data.historicalTrends ?? [],
    notifications: (data.notifications ?? []).map((n) => ({
      ...n,
      isDemoData: n.isDemoData ?? demoFlag,
    })),
    isDemoData: demoFlag,
  };
}
