import { motion } from 'framer-motion';
import { CheckCircle2, Cloud, FlaskConical, Save, Settings as SettingsIcon } from 'lucide-react';
import React, { useState } from 'react';
import { useAppContext } from '../context/AppContext';
import { useAuth } from '../hooks/useAuth';
import { useStations } from '../hooks/useStations';
import {
  isApiConfigured,
  isCognitoConfigured,
  isLocationMapConfigured,
} from '../services/awsConfig';
import type { ActivityType } from '../types/recommendation';

export function SettingsPage() {
  const { preferences, updatePreferences, demoMode } = useAppContext();
  const { user, cognitoConfigured } = useAuth();
  const { locations } = useStations();

  const [formState, setFormState] = useState(preferences);
  const [savedNotice, setSavedNotice] = useState(false);

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    updatePreferences(formState);
    setSavedNotice(true);
    setTimeout(() => setSavedNotice(false), 3000);
  };

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.3 }}
      className="space-y-6 max-w-4xl"
    >
      <div>
        <h1 className="text-2xl sm:text-3xl font-bold text-[#183448]">Settings & Preferences</h1>
        <p className="text-xs sm:text-sm text-[#718493] mt-0.5">
          Manage activity defaults, display units, notifications, and inspect AWS service status.
        </p>
      </div>

      {demoMode && (
        <div className="rounded-xl border border-amber-400/30 bg-amber-400/10 px-4 py-3 text-xs text-amber-900 flex items-center gap-2.5">
          <FlaskConical className="h-4 w-4 text-amber-700 shrink-0" />
          <span>
            AWS backend persistence is not connected. Changes saved here are stored locally as{' '}
            <strong>temporary demo preferences</strong>.
          </span>
        </div>
      )}

      <form onSubmit={handleSave} className="space-y-6">
        {/* Profile & Account */}
        <div className="glass-panel rounded-2xl p-6 space-y-4">
          <h2 className="text-base font-bold text-[#183448] flex items-center gap-2">
            <SettingsIcon className="h-4 w-4 text-[#183448]" />
            Profile & Account
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
            <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3.5">
              <p className="text-[#718493]">Account Name</p>
              <p className="text-sm font-semibold text-[#183448] mt-0.5">
                {user?.name || 'Demo Evaluator'}
              </p>
            </div>
            <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3.5">
              <p className="text-[#718493]">Authentication Mode</p>
              <p className="text-sm font-semibold text-[#183448] mt-0.5">
                {cognitoConfigured ? 'Amazon Cognito' : 'Demo Access (Unconfigured Cognito)'}
              </p>
            </div>
          </div>
        </div>

        {/* Outdoor & Forecast Preferences */}
        <div className="glass-panel rounded-2xl p-6 space-y-4">
          <h2 className="text-base font-bold text-[#183448]">Outdoor & Forecast Defaults</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor="set-loc" className="block text-xs text-[#183448] mb-1.5">
                Preferred Location
              </label>
              <select
                id="set-loc"
                value={formState.preferredLocationId}
                onChange={(e) =>
                  setFormState({ ...formState, preferredLocationId: e.target.value })
                }
                className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] px-3 py-2 text-xs text-[#183448]"
              >
                {locations.map((loc) => (
                  <option key={loc.locationId} value={loc.locationId}>
                    {loc.name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="set-act" className="block text-xs text-[#183448] mb-1.5">
                Preferred Activity
              </label>
              <select
                id="set-act"
                value={formState.preferredActivity}
                onChange={(e) =>
                  setFormState({
                    ...formState,
                    preferredActivity: e.target.value as ActivityType,
                  })
                }
                className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] px-3 py-2 text-xs text-[#183448]"
              >
                <option value="walking">Walking</option>
                <option value="jogging">Jogging</option>
                <option value="cycling">Cycling</option>
                <option value="outdoor_exercise">Outdoor Exercise</option>
                <option value="outdoor_sports">Outdoor Sports</option>
              </select>
            </div>

            <div>
              <label htmlFor="set-dur" className="block text-xs text-[#183448] mb-1.5">
                Preferred Forecast Window Duration
              </label>
              <select
                id="set-dur"
                value={formState.preferredDurationHours}
                onChange={(e) =>
                  setFormState({
                    ...formState,
                    preferredDurationHours: Number(e.target.value),
                  })
                }
                className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] px-3 py-2 text-xs text-[#183448]"
              >
                <option value={1}>1 hour</option>
                <option value={2}>2 hours</option>
                <option value={3}>3 hours</option>
                <option value={4}>4 hours</option>
              </select>
            </div>

            <div>
              <label htmlFor="set-temp" className="block text-xs text-[#183448] mb-1.5">
                Temperature Unit
              </label>
              <select
                id="set-temp"
                value={formState.tempUnit}
                onChange={(e) =>
                  setFormState({
                    ...formState,
                    tempUnit: e.target.value as 'C' | 'F',
                  })
                }
                className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] px-3 py-2 text-xs text-[#183448]"
              >
                <option value="C">Celsius (°C)</option>
                <option value="F">Fahrenheit (°F)</option>
              </select>
            </div>
          </div>
        </div>

        {/* Notification Preferences */}
        <div className="glass-panel rounded-2xl p-6 space-y-4">
          <h2 className="text-base font-bold text-[#183448]">Notification Preferences</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs text-[#183448]">
            {[
              { key: 'newObservations', label: 'New air-quality observation available' },
              { key: 'forecastUpdates', label: 'Hourly forecast updated' },
              { key: 'stationRefreshes', label: 'Nearby station data refreshed' },
              { key: 'recommendationChanges', label: 'Clear Air Window recommendation updated' },
            ].map((item) => {
              const k = item.key as keyof typeof formState.notifications;
              return (
                <label
                  key={item.key}
                  className="flex items-center gap-2.5 rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3 cursor-pointer"
                >
                  <input
                    type="checkbox"
                    checked={formState.notifications[k]}
                    onChange={(e) =>
                      setFormState({
                        ...formState,
                        notifications: {
                          ...formState.notifications,
                          [k]: e.target.checked,
                        },
                      })
                    }
                    className="rounded border-[#E3EBF0] bg-[#F7FAFC] text-[#183448]"
                  />
                  <span>{item.label}</span>
                </label>
              );
            })}
          </div>
        </div>

        {/* AWS Data Source Status */}
        <div className="glass-panel rounded-2xl p-6 space-y-3">
          <h2 className="text-base font-bold text-[#183448] flex items-center gap-2">
            <Cloud className="h-4 w-4 text-[#183448]" />
            AWS Integration Status
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
            <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3">
              <p className="text-[#718493]">Amazon API Gateway</p>
              <p className="font-semibold text-[#183448] mt-0.5">
                {isApiConfigured() ? 'Configured' : 'Unconfigured (Demo Mode)'}
              </p>
            </div>
            <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3">
              <p className="text-[#718493]">Amazon Location Service</p>
              <p className="font-semibold text-[#183448] mt-0.5">
                {isLocationMapConfigured() ? 'Configured' : 'Unconfigured (Demo Topology)'}
              </p>
            </div>
            <div className="rounded-xl bg-[#F7FAFC] border border-[#E3EBF0] p-3">
              <p className="text-[#718493]">Amazon Cognito</p>
              <p className="font-semibold text-[#183448] mt-0.5">
                {isCognitoConfigured() ? 'Configured' : 'Unconfigured (Demo Access)'}
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center justify-between">
          {savedNotice ? (
            <span className="inline-flex items-center gap-1.5 text-xs font-medium text-[#6EAA91]">
              <CheckCircle2 className="h-4 w-4" />
              {demoMode ? 'Demo preferences saved locally.' : 'Preferences saved.'}
            </span>
          ) : (
            <span />
          )}

          <button
            type="submit"
            className="inline-flex items-center gap-2 rounded-xl bg-[#397FA8] hover:bg-[#2F6D91] px-5 py-2.5 text-sm font-semibold text-white hover:brightness-110 transition"
          >
            <Save className="h-4 w-4" />
            Save Preferences
          </button>
        </div>
      </form>
    </motion.div>
  );
}
