import { useCallback, useEffect, useState } from 'react';
import { fetchStations } from '../services/stationsService';
import type { LocationOption, MonitoringStation } from '../types/station';

export function useStations(locationId?: string) {
  const [stations, setStations] = useState<MonitoringStation[]>([]);
  const [locations, setLocations] = useState<LocationOption[]>([]);
  const [isDemoData, setIsDemoData] = useState(true);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchStations(locationId ? { locationId } : undefined);
      setStations(res.stations);
      setLocations(res.locations);
      setIsDemoData(res.isDemoData);
    } catch (err) {
      setStations([]);
      setLocations([]);
      setError(err instanceof Error ? err.message : 'Unable to load monitoring stations.');
    } finally {
      setLoading(false);
    }
  }, [locationId]);

  useEffect(() => {
    void load();
  }, [load]);

  return { stations, locations, isDemoData, loading, error, retry: load };
}
