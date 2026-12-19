export interface AwsEnvironmentConfig {
  demoModeFlag: boolean;
  apiBaseUrl: string;
  awsRegion: string;
  locationMapName: string;
  cognitoUserPoolId: string;
  cognitoClientId: string;
}

export const awsEnv: AwsEnvironmentConfig = {
  demoModeFlag: import.meta.env.VITE_DEMO_MODE !== 'false',
  apiBaseUrl: (import.meta.env.VITE_API_BASE_URL ?? '').trim().replace(/\/+$/, ''),
  awsRegion: (import.meta.env.VITE_AWS_REGION ?? '').trim(),
  locationMapName: (import.meta.env.VITE_LOCATION_MAP_NAME ?? '').trim(),
  cognitoUserPoolId: (import.meta.env.VITE_COGNITO_USER_POOL_ID ?? '').trim(),
  cognitoClientId: (import.meta.env.VITE_COGNITO_CLIENT_ID ?? '').trim(),
};

export function isApiConfigured(): boolean {
  return Boolean(awsEnv.apiBaseUrl);
}

export function isLocationMapConfigured(): boolean {
  return Boolean(awsEnv.awsRegion && awsEnv.locationMapName);
}

export function isCognitoConfigured(): boolean {
  return Boolean(awsEnv.awsRegion && awsEnv.cognitoUserPoolId && awsEnv.cognitoClientId);
}

/**
 * Application runs in strict Demo Mode whenever VITE_DEMO_MODE is not 'false'
 * OR when VITE_API_BASE_URL is not configured.
 */
export function isDemoMode(): boolean {
  return awsEnv.demoModeFlag || !isApiConfigured();
}
