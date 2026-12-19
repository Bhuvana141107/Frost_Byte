import { awsEnv, isLocationMapConfigured } from './awsConfig';

export interface AmazonLocationStatus {
  configured: boolean;
  region: string;
  mapName: string;
  message: string;
}

export function getAmazonLocationStatus(): AmazonLocationStatus {
  if (isLocationMapConfigured()) {
    return {
      configured: true,
      region: awsEnv.awsRegion,
      mapName: awsEnv.locationMapName,
      message: `Amazon Location Service map "${awsEnv.locationMapName}" configured in ${awsEnv.awsRegion}.`,
    };
  }

  return {
    configured: false,
    region: awsEnv.awsRegion || 'Not configured',
    mapName: awsEnv.locationMapName || 'Not configured',
    message:
      'Amazon Location Service map resource (VITE_LOCATION_MAP_NAME & VITE_AWS_REGION) is not configured. Displaying interactive Demo Station Topology without third-party map providers.',
  };
}
