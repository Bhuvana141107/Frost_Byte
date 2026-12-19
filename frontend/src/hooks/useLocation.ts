import { useMemo } from 'react';
import { getAmazonLocationStatus } from '../services/locationService';

export function useLocation() {
  return useMemo(() => getAmazonLocationStatus(), []);
}
