export type ActivityType =
  | 'walking'
  | 'jogging'
  | 'cycling'
  | 'outdoor_exercise'
  | 'outdoor_sports';

export type PlanningPreference =
  | 'general'
  | 'sensitive_groups'
  | 'lowest_pollution';

export type ConfidenceLevel = 'High' | 'Moderate' | 'Low' | 'Insufficient Data';

export interface RecommendedInterval {
  id: string;
  startTime: string;
  endTime: string;
  startLabel: string;
  endLabel: string;
  expectedAqi: number;
  expectedPm25: number | null;
  durationHours: number;
  reason: string;
  comparisonNote?: string;
}

export interface ClearAirRecommendation {
  locationId: string;
  locationName: string;
  hasSufficientData: boolean;
  insufficientDataMessage?: string;
  primaryWindow: RecommendedInterval | null;
  alternativeWindows: RecommendedInterval[];
  lowestPointInterval: {
    timeLabel: string;
    expectedAqi: number;
  } | null;
  confidence: ConfidenceLevel;
  confidenceReason: string;
  dataCompletenessPercent: number;
  availableForecastHours: number;
  lastForecastUpdate: string | null;
  uncertaintyNotice: string;
  isDemoData: boolean;
}
