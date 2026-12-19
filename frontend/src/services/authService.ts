import type { AuthUser, UserPreferences } from '../types/user';
import { awsEnv, isCognitoConfigured } from './awsConfig';

const SESSION_KEY = 'caw_auth_session_v1';
const PREFS_KEY = 'caw_user_prefs_v1';

export const DEFAULT_PREFERENCES: UserPreferences = {
  preferredLocationId: 'loc-northridge',
  preferredActivity: 'walking',
  preferredDurationHours: 2,
  planningPreference: 'general',
  aqiUnit: 'US_EPA',
  tempUnit: 'C',
  notifications: {
    newObservations: true,
    forecastUpdates: true,
    stationRefreshes: true,
    recommendationChanges: true,
  },
};

export function getAuthStatus(): {
  cognitoConfigured: boolean;
  region: string;
  userPoolId: string;
} {
  return {
    cognitoConfigured: isCognitoConfigured(),
    region: awsEnv.awsRegion,
    userPoolId: awsEnv.cognitoUserPoolId,
  };
}

export function getStoredUser(): AuthUser | null {
  try {
    const raw = localStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    return JSON.parse(raw) as AuthUser;
  } catch {
    return null;
  }
}

export async function signInWithEmail(email: string, password: string): Promise<AuthUser> {
  if (!email.trim() || !password.trim()) {
    throw new Error('Please enter both your email address and password.');
  }

  if (isCognitoConfigured()) {
    // When Cognito User Pool & Client ID are configured, integrate with Amazon Cognito Identity SDK / Hosted UI.
    // Never invent a fake Cognito response.
    throw new Error(
      'Amazon Cognito User Pool is configured, but the Cognito SRP client endpoint is not yet bound in this build. Use Demo Access or complete Cognito SDK binding.'
    );
  }

  // Clearly labelled Demo Access when Cognito is not configured
  await new Promise((r) => setTimeout(r, 400));
  const user: AuthUser = {
    id: 'demo-user-01',
    name: email.split('@')[0] || 'Demo Evaluator',
    email: email.trim(),
    authMode: 'demo',
  };
  localStorage.setItem(SESSION_KEY, JSON.stringify(user));
  return user;
}

export async function enterDemoAccess(): Promise<AuthUser> {
  await new Promise((r) => setTimeout(r, 250));
  const user: AuthUser = {
    id: 'demo-user-01',
    name: 'Demo Evaluator',
    email: 'demo@clearairwindow.example',
    authMode: 'demo',
  };
  localStorage.setItem(SESSION_KEY, JSON.stringify(user));
  return user;
}

export async function registerAccount(
  name: string,
  email: string,
  password: string
): Promise<AuthUser> {
  if (!name.trim() || !email.trim() || password.length < 8) {
    throw new Error('Please provide your name, a valid email, and a password of at least 8 characters.');
  }

  if (isCognitoConfigured()) {
    throw new Error(
      'Amazon Cognito registration requires active Cognito SDK binding for your configured User Pool.'
    );
  }

  await new Promise((r) => setTimeout(r, 400));
  const user: AuthUser = {
    id: 'demo-user-01',
    name: name.trim(),
    email: email.trim(),
    authMode: 'demo',
  };
  localStorage.setItem(SESSION_KEY, JSON.stringify(user));
  return user;
}

export function signOutUser(): void {
  localStorage.removeItem(SESSION_KEY);
}

export function getStoredPreferences(): UserPreferences {
  try {
    const raw = localStorage.getItem(PREFS_KEY);
    if (!raw) return DEFAULT_PREFERENCES;
    return { ...DEFAULT_PREFERENCES, ...(JSON.parse(raw) as Partial<UserPreferences>) };
  } catch {
    return DEFAULT_PREFERENCES;
  }
}

export function saveStoredPreferences(prefs: UserPreferences): void {
  localStorage.setItem(PREFS_KEY, JSON.stringify(prefs));
}
