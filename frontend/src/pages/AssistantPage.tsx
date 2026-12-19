import { motion } from 'framer-motion';
import { Bot, Send, ShieldAlert, Sparkles, User } from 'lucide-react';
import React, { useState } from 'react';
import { useAppContext } from '../context/AppContext';
import { useStations } from '../hooks/useStations';
import { apiPost } from '../services/apiClient';
import { isDemoMode } from '../services/awsConfig';
import type { ActivityType, PlanningPreference } from '../types/recommendation';
import { useAirQuality } from '../hooks/useAirQuality';
import { useRecommendations } from '../hooks/useRecommendations';
import { getAqiMeta } from '../utils/aqiUtils';

interface ChatMessage {
  id: string;
  sender: 'assistant' | 'user';
  text: string;
}

const ACTIVITIES: { id: ActivityType; label: string }[] = [
  { id: 'walking', label: 'Walking' },
  { id: 'jogging', label: 'Jogging' },
  { id: 'cycling', label: 'Cycling' },
  { id: 'outdoor_exercise', label: 'Outdoor Exercise' },
  { id: 'outdoor_sports', label: 'Outdoor Sports' },
];

const QUICK_PROMPTS = [
  'When is the better time to go jogging?',
  'How is the air quality near my location?',
  'Compare the next six hours.',
  'Is tomorrow morning relatively better than today evening?',
];

export function AssistantPage() {
  const { selectedLocationId, setSelectedLocationId, preferences } = useAppContext();
  const { locations } = useStations();
  const [activity, setActivity] = useState<ActivityType>(preferences.preferredActivity);
  const [planningPref, setPlanningPref] = useState<PlanningPreference>(
    preferences.planningPreference
  );
  const [durationHours, setDurationHours] = useState<number>(preferences.preferredDurationHours);
  const [input, setInput] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const { observation } = useAirQuality(selectedLocationId);
  const { recommendation, hourlyForecast } = useRecommendations({
    locationId: selectedLocationId,
    hours: 24,
    durationHours,
    activity,
    preference: planningPref,
  });

  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 'welcome',
      sender: 'assistant',
      text: 'Hello! I am your rule-based Personal Air Assistant. Select your planned activity and preferences on the left, then ask about current readings, the next 6 hours, or your Clear Air Window. Note: In Demo Mode I use available sample forecast records and do not provide medical advice.',
    },
  ]);

  const buildRuleBasedReply = (question: string): string => {
    const q = question.toLowerCase();
    const locName = observation?.locationName ?? 'your selected location';
    const actLabel = ACTIVITIES.find((a) => a.id === activity)?.label.toLowerCase() ?? activity;
    const prefix = observation?.isDemoData ? '[Sample Demo Forecast] ' : '';

    if (q.includes('six hours') || q.includes('6 hours') || q.includes('compare')) {
      const nextSix = hourlyForecast.slice(0, 6).filter((p) => p.aqi !== null);
      if (nextSix.length === 0) {
        return `${prefix}Not enough hourly forecast points are available to compare the next 6 hours for ${locName}.`;
      }
      const aqis = nextSix.map((p) => p.aqi as number);
      const minPt = [...nextSix].sort((a, b) => (a.aqi ?? 999) - (b.aqi ?? 999))[0];
      const maxPt = [...nextSix].sort((a, b) => (b.aqi ?? 0) - (a.aqi ?? 0))[0];
      return `${prefix}Across the next ${nextSix.length} available hours in ${locName}, forecast AQI ranges from ${Math.min(...aqis)} (around ${minPt.hourLabel}) to ${Math.max(...aqis)} (around ${maxPt.hourLabel}). Remember that forecasts carry winter meteorological uncertainty.`;
    }

    if (q.includes('how is') || q.includes('current') || q.includes('near my location')) {
      if (!observation || observation.aqi === null) {
        return `${prefix}Current air-quality telemetry is unavailable for ${locName}.`;
      }
      const meta = getAqiMeta(observation.aqi);
      return `${prefix}${locName} currently reports AQI ${observation.aqi} (${meta.category}), PM2.5 at ${observation.pm25 ?? '—'} µg/m³, and PM10 at ${observation.pm10 ?? '—'} µg/m³. Trend: ${observation.trend.replace('_', ' ')}. ${observation.explanation}`;
    }

    if (q.includes('morning') || q.includes('evening') || q.includes('when') || q.includes('better') || q.includes('jog') || q.includes('walk') || q.includes('cycl')) {
      if (!recommendation || !recommendation.hasSufficientData || !recommendation.primaryWindow) {
        return `${prefix}Not enough forecast information is available to generate a reliable ${durationHours}-hour window for ${actLabel} in ${locName}.`;
      }
      const pw = recommendation.primaryWindow;
      const sensitiveNote =
        planningPref === 'sensitive_groups'
          ? ' Because you selected Sensitive Groups Guidance, consider keeping exertion moderate and monitoring symptoms.'
          : '';
      return `${prefix}For a ${durationHours}-hour ${actLabel} session in ${locName}, the relatively better forecast interval is ${pw.startLabel} – ${pw.endLabel} with an expected AQI of ${pw.expectedAqi} (confidence: ${recommendation.confidence}). ${pw.reason}${sensitiveNote} Note: Lower forecast pollution is relative and not a guarantee of completely clean air.`;
    }

    if (recommendation?.hasSufficientData && recommendation.primaryWindow) {
      const pw = recommendation.primaryWindow;
      return `${prefix}For ${locName} (${actLabel}, ${durationHours}h), the best available forecast window is ${pw.startLabel} – ${pw.endLabel} (Expected AQI: ${pw.expectedAqi}). You can ask about current air quality, the next 6 hours, or alternative windows.`;
    }

    return `${prefix}I can help summarize current readings, compare the next 6 hours, or identify your Clear Air Window using available forecast records for ${locName}.`;
  };

  const sendMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || submitting) return;
    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      sender: 'user',
      text: trimmed,
    };
    setMessages((prev) => [...prev, userMsg]);
    setInput('');
    setSubmitting(true);

    try {
      let replyText: string;
      if (!isDemoMode()) {
        const res = await apiPost<{ answer: string }>('/assistant', {
          question: trimmed,
          locationId: selectedLocationId,
          activity,
          preference: planningPref,
          durationHours,
        });
        replyText = res.answer;
      } else {
        replyText = buildRuleBasedReply(trimmed);
      }
      setMessages((prev) => [
        ...prev,
        { id: `a-${Date.now() + 1}`, sender: 'assistant', text: replyText },
      ]);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to reach assistant backend.';
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now() + 1}`,
          sender: 'assistant',
          text: `Could not retrieve a live assistant response (${msg}). No forecast recommendation was invented.`,
        },
      ]);
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void sendMessage(input);
  };

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.3 }}
      className="space-y-6"
    >
      <div>
        <h1 className="text-2xl sm:text-3xl font-bold text-[#183448]">Personal Air Assistant</h1>
        <p className="text-xs sm:text-sm text-[#718493] mt-0.5">
          Tailored outdoor activity planning powered by Clear Air Window forecast records.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Preferences Panel */}
        <div className="lg:col-span-4 space-y-4">
          <div className="glass-panel rounded-2xl p-5 space-y-4">
            <h2 className="text-sm font-bold text-[#183448] flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-[#183448]" />
              Activity & Planning Profile
            </h2>

            {locations.length > 0 && (
              <div className="space-y-1.5">
                <label htmlFor="asst-loc" className="block text-[11px] uppercase tracking-wider text-[#718493]">
                  Location
                </label>
                <select
                  id="asst-loc"
                  value={selectedLocationId}
                  onChange={(e) => setSelectedLocationId(e.target.value)}
                  className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] px-3 py-2 text-xs text-[#183448]"
                >
                  {locations.map((loc) => (
                    <option key={loc.locationId} value={loc.locationId}>
                      {loc.name}
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="space-y-2">
              <label className="block text-[11px] uppercase tracking-wider text-[#718493]">
                Select Activity
              </label>
              <div className="flex flex-wrap gap-2">
                {ACTIVITIES.map((act) => (
                  <button
                    key={act.id}
                    type="button"
                    onClick={() => setActivity(act.id)}
                    className={`rounded-xl px-3 py-1.5 text-xs font-medium border transition ${
                      activity === act.id
                        ? 'bg-[#397FA8]/15 border-[#397FA8] text-[#183448]'
                        : 'bg-[#F7FAFC] border-[#E3EBF0] text-[#183448] hover:border-slate-500'
                    }`}
                  >
                    {act.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="asst-pref" className="block text-[11px] uppercase tracking-wider text-[#718493]">
                Planning Preference
              </label>
              <select
                id="asst-pref"
                value={planningPref}
                onChange={(e) => setPlanningPref(e.target.value as PlanningPreference)}
                className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] px-3 py-2 text-xs text-[#183448]"
              >
                <option value="general">General Outdoor Planning</option>
                <option value="sensitive_groups">Sensitive Groups Guidance</option>
                <option value="lowest_pollution">Prefer Lower Pollution Periods</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="asst-dur" className="block text-[11px] uppercase tracking-wider text-[#718493]">
                Preferred Duration
              </label>
              <select
                id="asst-dur"
                value={durationHours}
                onChange={(e) => setDurationHours(Number(e.target.value))}
                className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] px-3 py-2 text-xs text-[#183448]"
              >
                <option value={1}>1 hour</option>
                <option value={2}>2 hours</option>
                <option value={3}>3 hours</option>
                <option value={4}>4 hours</option>
              </select>
            </div>
          </div>

          <div className="rounded-2xl border border-[#E3EBF0] bg-white p-4 text-[11px] text-[#718493] space-y-2">
            <div className="flex items-center gap-1.5 text-[#183448] font-semibold">
              <ShieldAlert className="h-4 w-4 text-[#183448]" />
              <span>Assistant Scope & Limitations</span>
            </div>
            <p className="leading-relaxed">
              This assistant uses deterministic rules over available forecast records (AWS Lambda
              endpoint ready when configured). It does not connect to an external LLM, never
              provides medical diagnoses, and never guarantees outdoor air safety.
            </p>
          </div>
        </div>

        {/* Conversational Interface */}
        <div className="lg:col-span-8 glass-panel-glow rounded-3xl p-4 sm:p-6 flex flex-col h-[540px]">
          <div className="flex-1 overflow-y-auto space-y-4 pr-1">
            {messages.map((m) => (
              <div
                key={m.id}
                className={`flex items-start gap-3 ${
                  m.sender === 'user' ? 'flex-row-reverse' : ''
                }`}
              >
                <div
                  className={`flex h-8 w-8 items-center justify-center rounded-xl shrink-0 ${
                    m.sender === 'assistant'
                      ? 'bg-[#397FA8]/15 text-[#183448] border border-[#397FA8]/30'
                      : 'bg-[#397FA8]/15 text-[#397FA8] border border-[#397FA8]/30'
                  }`}
                >
                  {m.sender === 'assistant' ? (
                    <Bot className="h-4 w-4" />
                  ) : (
                    <User className="h-4 w-4" />
                  )}
                </div>
                <div
                  className={`max-w-[82%] rounded-2xl px-4 py-3 text-xs sm:text-sm leading-relaxed ${
                    m.sender === 'assistant'
                      ? 'bg-[#F7FAFC] border border-[#E3EBF0] text-[#183448]'
                      : 'bg-[#397FA8]/15 border border-[#397FA8]/30 text-[#183448]'
                  }`}
                >
                  {m.text}
                </div>
              </div>
            ))}
          </div>

          {/* Quick Prompt Chips */}
          <div className="pt-3 pb-2 flex flex-wrap gap-2 border-t border-[#E3EBF0] mt-3">
            {QUICK_PROMPTS.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => sendMessage(q)}
                className="rounded-full border border-[#E3EBF0] bg-[#F7FAFC] px-3 py-1 text-[11px] text-[#183448] hover:border-[#397FA8]/50 hover:text-[#183448] transition"
              >
                {q}
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmit} className="flex items-center gap-2 pt-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about timing your outdoor activity..."
              className="flex-1 rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] px-4 py-2.5 text-xs sm:text-sm text-[#183448] placeholder:text-[#718493] focus:border-[#397FA8] focus:outline-none"
            />
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center justify-center rounded-xl bg-[#397FA8] hover:bg-[#2F6D91] disabled:opacity-60 px-4 py-2.5 text-sm font-semibold text-white hover:brightness-110 transition"
              aria-label="Send message"
            >
              <Send className="h-4 w-4" />
            </button>
          </form>
        </div>
      </div>
    </motion.div>
  );
}
