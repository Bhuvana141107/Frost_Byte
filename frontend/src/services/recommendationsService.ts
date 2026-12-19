import { DEMO_FORECASTS } from '../data/demoForecast';
import { DEMO_LOCATIONS } from '../data/demoStations';
import type { HourlyForecastPoint } from '../types/airQuality';
import type {
  ActivityType,
  ClearAirRecommendation,
  PlanningPreference,
} from '../types/recommendation';
import { computeClearAirRecommendation } from '../utils/recommendationUtils';
import { apiGet } from './apiClient';
import { isDemoMode } from './awsConfig';

export interface RecommendationsResponse {
  recommendation: ClearAirRecommendation;
  hourlyForecast: HourlyForecastPoint[];
  isDemoData: boolean;
}

export async function fetchRecommendations(params: {
  locationId: string;
  stationId?: string;
  latitude?: number;
  longitude?: number;
  hours?: number;
  durationHours?: number;
  activity?: ActivityType;
  preference?: PlanningPreference;
}): Promise<RecommendationsResponse> {
  const requestedHours = params.hours ?? 24;
  const durationHours = params.durationHours ?? 2;
  const activity = params.activity ?? 'walking';
  const preference = params.preference ?? 'general';

  if (isDemoMode()) {
    await new Promise((r) => setTimeout(r, 220));
    const allForecast = DEMO_FORECASTS[params.locationId] ?? [];
    const slicedForecast = allForecast.slice(0, requestedHours);
    const loc = DEMO_LOCATIONS.find((l) => l.locationId === params.locationId);
    const locationName = loc?.name ?? 'Selected Location';

    const recommendation = computeClearAirRecommendation({
      locationId: params.locationId,
      locationName,
      forecast: slicedForecast,
      durationHours,
      activity,
      preference,
      lastForecastUpdate: new Date(Date.now() - 12 * 60000).toISOString(),
      isDemoData: true,
    });

    return {
      recommendation,
      hourlyForecast: slicedForecast,
      isDemoData: true,
    };
  }

  const data = await apiGet<{
    recommendation?: ClearAirRecommendation;
    hourlyForecast: HourlyForecastPoint[];
    lastForecastUpdate?: string;
    locationName?: string;
  }>('/recommendations', {
    locationId: params.locationId,
    stationId: params.stationId,
    latitude: params.latitude,
    longitude: params.longitude,
    hours: requestedHours,
  });

  const forecast = data.hourlyForecast ?? [];
  const backendIsDemo = data.recommendation?.isDemoData ?? false;
  const useClientWindow =
    !data.recommendation || durationHours !== 1 || preference !== 'general' || activity !== 'walking';
  const recommendation = useClientWindow
    ? computeClearAirRecommendation({
        locationId: params.locationId,
        locationName: data.locationName ?? params.locationId,
        forecast,
        durationHours,
        activity,
        preference,
        lastForecastUpdate: data.lastForecastUpdate ?? null,
        isDemoData: backendIsDemo,
      })
    : { ...data.recommendation!, isDemoData: backendIsDemo };

  return {
    recommendation,
    hourlyForecast: forecast,
    isDemoData: recommendation.isDemoData,
  };
}
