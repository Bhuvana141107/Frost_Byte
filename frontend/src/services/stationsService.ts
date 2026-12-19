import { DEMO_LOCATIONS, DEMO_STATIONS } from '../data/demoStations';
import type { LocationOption, MonitoringStation } from '../types/station';
import { apiGet } from './apiClient';
import { isDemoMode } from './awsConfig';

export interface StationsResponse {
  stations: MonitoringStation[];
  locations: LocationOption[];
  isDemoData: boolean;
}

export async function fetchStations(params?: {
  locationId?: string;
  latitude?: number;
  longitude?: number;
}): Promise<StationsResponse> {
  if (isDemoMode()) {
    await new Promise((r) => setTimeout(r, 180));
    const filtered = params?.locationId
      ? DEMO_STATIONS.filter((s) => s.locationId === params.locationId)
      : DEMO_STATIONS;
    return {
      stations: filtered.length > 0 ? filtered : DEMO_STATIONS,
      locations: DEMO_LOCATIONS,
      isDemoData: true,
    };
  }

  const data = await apiGet<{
    stations: MonitoringStation[];
    locations?: LocationOption[];
  }>('/stations', { ...params, format: 'frontend' });

  const stations = (data.stations ?? []).map((s) => ({
    ...s,
    isDemoData: s.isDemoData ?? false,
  }));
  const locations: LocationOption[] =
    data.locations ??
    stations.map((s) => ({
      locationId: s.locationId,
      name: s.neighborhood || s.name,
      region: s.city,
      latitude: s.latitude,
      longitude: s.longitude,
      primaryStationId: s.stationId,
    }));

  return {
    stations,
    locations,
    isDemoData: stations.some((s) => s.isDemoData),
  };
}
