export type DataFreshness = 'recent' | 'aging' | 'stale' | 'unavailable';

export interface MonitoringStation {
  stationId: string;
  locationId: string;
  name: string;
  neighborhood: string;
  city: string;
  latitude: number;
  longitude: number;
  distanceKm: number;
  aqi: number | null;
  pm25: number | null;
  pm10: number | null;
  lastObservedAt: string | null;
  freshness: DataFreshness;
  source: string;
  sensorStatus: 'operational' | 'intermittent' | 'offline';
  elevationMeters?: number;
  isDemoData: boolean;
}

export interface LocationOption {
  locationId: string;
  name: string;
  region: string;
  latitude: number;
  longitude: number;
  primaryStationId: string;
}
