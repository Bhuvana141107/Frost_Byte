import type { ActivityType, PlanningPreference } from './recommendation';

export interface AuthUser {
  id: string;
  name: string;
  email: string;
  authMode: 'cognito' | 'demo';
}

export interface UserPreferences {
  preferredLocationId: string;
  preferredActivity: ActivityType;
  preferredDurationHours: number;
  planningPreference: PlanningPreference;
  aqiUnit: 'US_EPA' | 'CAQI';
  tempUnit: 'C' | 'F';
  notifications: {
    newObservations: boolean;
    forecastUpdates: boolean;
    stationRefreshes: boolean;
    recommendationChanges: boolean;
  };
}

export interface AppNotification {
  id: string;
  title: string;
  message: string;
  timestamp: string;
  category: 'observation' | 'forecast' | 'station' | 'recommendation';
  read: boolean;
  isDemoData: boolean;
}
