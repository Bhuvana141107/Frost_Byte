import { useCallback, useEffect, useState } from 'react';
import { fetchAirQuality } from '../services/airQualityService';
import type { AirQualityObservation, HistoricalTrendPoint } from '../types/airQuality';
import type { AppNotification } from '../types/user';

export function useAirQuality(locationId: string, stationId?: string) {
  const [observation, setObservation] = useState<AirQualityObservation | null>(null);
  const [historicalTrends, setHistoricalTrends] = useState<HistoricalTrendPoint[]>([]);
  const [notifications, setNotifications] = useState<AppNotification[]>([]);
  const [isDemoData, setIsDemoData] = useState(true);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchAirQuality({ locationId, stationId });
      setObservation(res.observation);
      setHistoricalTrends(res.historicalTrends);
      setNotifications(res.notifications);
      setIsDemoData(res.isDemoData);
    } catch (err) {
      setObservation(null);
      setHistoricalTrends([]);
      setNotifications([]);
      setError(err instanceof Error ? err.message : 'Unable to load air-quality observations.');
    } finally {
      setLoading(false);
    }
  }, [locationId, stationId]);

  useEffect(() => {
    void load();
  }, [load]);

  return {
    observation,
    historicalTrends,
    notifications,
    isDemoData,
    loading,
    error,
    retry: load,
  };
}
