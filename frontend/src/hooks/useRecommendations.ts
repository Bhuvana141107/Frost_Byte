import { useCallback, useEffect, useState } from 'react';
import { fetchRecommendations } from '../services/recommendationsService';
import type { HourlyForecastPoint } from '../types/airQuality';
import type {
  ActivityType,
  ClearAirRecommendation,
  PlanningPreference,
} from '../types/recommendation';

export function useRecommendations(params: {
  locationId: string;
  hours?: number;
  durationHours?: number;
  activity?: ActivityType;
  preference?: PlanningPreference;
}) {
  const { locationId, hours = 24, durationHours = 2, activity = 'walking', preference = 'general' } = params;

  const [recommendation, setRecommendation] = useState<ClearAirRecommendation | null>(null);
  const [hourlyForecast, setHourlyForecast] = useState<HourlyForecastPoint[]>([]);
  const [isDemoData, setIsDemoData] = useState(true);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchRecommendations({
        locationId,
        hours,
        durationHours,
        activity,
        preference,
      });
      setRecommendation(res.recommendation);
      setHourlyForecast(res.hourlyForecast);
      setIsDemoData(res.isDemoData);
    } catch (err) {
      setRecommendation(null);
      setHourlyForecast([]);
      setError(err instanceof Error ? err.message : 'Unable to load Clear Air Window recommendations.');
    } finally {
      setLoading(false);
    }
  }, [locationId, hours, durationHours, activity, preference]);

  useEffect(() => {
    void load();
  }, [load]);

  return {
    recommendation,
    hourlyForecast,
    isDemoData,
    loading,
    error,
    retry: load,
  };
}
