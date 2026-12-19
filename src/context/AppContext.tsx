import React, { createContext, useContext, useState } from 'react';
import { getStoredPreferences, saveStoredPreferences } from '../services/authService';
import { isDemoMode } from '../services/awsConfig';
import type { UserPreferences } from '../types/user';

interface AppContextValue {
  selectedLocationId: string;
  setSelectedLocationId: (id: string) => void;
  preferences: UserPreferences;
  updatePreferences: (next: Partial<UserPreferences>) => void;
  demoMode: boolean;
}

const AppContext = createContext<AppContextValue | undefined>(undefined);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [preferences, setPreferences] = useState<UserPreferences>(() => getStoredPreferences());
  const [selectedLocationId, setSelectedLocationId] = useState<string>(
    () => getStoredPreferences().preferredLocationId || 'loc-northridge'
  );
  const demoMode = isDemoMode();

  const updatePreferences = (next: Partial<UserPreferences>) => {
    setPreferences((prev) => {
      const updated = { ...prev, ...next };
      saveStoredPreferences(updated);
      if (next.preferredLocationId) {
        setSelectedLocationId(next.preferredLocationId);
      }
      return updated;
    });
  };

  return (
    <AppContext.Provider
      value={{
        selectedLocationId,
        setSelectedLocationId,
        preferences,
        updatePreferences,
        demoMode,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useAppContext() {
  const ctx = useContext(AppContext);
  if (!ctx) {
    throw new Error('useAppContext must be used inside AppProvider');
  }
  return ctx;
}
