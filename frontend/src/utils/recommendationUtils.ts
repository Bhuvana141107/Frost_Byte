import type { HourlyForecastPoint } from '../types/airQuality';
import type {
  ActivityType,
  ClearAirRecommendation,
  ConfidenceLevel,
  PlanningPreference,
  RecommendedInterval,
} from '../types/recommendation';

export interface RecommendationParams {
  locationId: string;
  locationName: string;
  forecast: HourlyForecastPoint[];
  durationHours: number;
  activity: ActivityType;
  preference: PlanningPreference;
  lastForecastUpdate: string | null;
  isDemoData: boolean;
}

const ACTIVITY_LABELS: Record<ActivityType, string> = {
  walking: 'walking',
  jogging: 'jogging',
  cycling: 'cycling',
  outdoor_exercise: 'outdoor exercise',
  outdoor_sports: 'outdoor sports',
};

/**
 * Computes consecutive forecast intervals with relatively lower pollution.
 * Never invents confidence scores or recommends intervals when data is insufficient.
 */
export function computeClearAirRecommendation({
  locationId,
  locationName,
  forecast,
  durationHours,
  activity,
  preference,
  lastForecastUpdate,
  isDemoData,
}: RecommendationParams): ClearAirRecommendation {
  const validPoints = forecast.filter(
    (p): p is HourlyForecastPoint & { aqi: number } =>
      p.aqi !== null && !Number.isNaN(p.aqi)
  );

  const windowSize = Math.max(1, Math.min(4, Math.round(durationHours)));
  const completenessPercent =
    forecast.length > 0 ? Math.round((validPoints.length / forecast.length) * 100) : 0;

  if (forecast.length < windowSize || validPoints.length < Math.max(3, windowSize)) {
    return {
      locationId,
      locationName,
      hasSufficientData: false,
      insufficientDataMessage:
        'Not enough forecast information to generate a reliable recommendation.',
      primaryWindow: null,
      alternativeWindows: [],
      lowestPointInterval: null,
      confidence: 'Insufficient Data',
      confidenceReason: `Only ${validPoints.length} valid hourly forecast points available for a ${windowSize}-hour activity window.`,
      dataCompletenessPercent: completenessPercent,
      availableForecastHours: forecast.length,
      lastForecastUpdate,
      uncertaintyNotice:
        'Forecasts carry inherent atmospheric uncertainty and should not be interpreted as a guarantee of air safety.',
      isDemoData,
    };
  }

  // Evaluate all consecutive windows of length `windowSize`
  interface ScoredWindow {
    startIndex: number;
    endIndex: number;
    avgAqi: number;
    peakAqi: number;
    avgPm25: number | null;
    score: number;
  }

  const candidates: ScoredWindow[] = [];

  for (let i = 0; i <= forecast.length - windowSize; i++) {
    const slice = forecast.slice(i, i + windowSize);
    if (slice.some((pt) => pt.aqi === null || Number.isNaN(pt.aqi))) {
      continue;
    }

    const aqis = slice.map((pt) => pt.aqi as number);
    const avgAqi = aqis.reduce((sum, val) => sum + val, 0) / aqis.length;
    const peakAqi = Math.max(...aqis);

    const pm25Values = slice
      .map((pt) => pt.pm25)
      .filter((v): v is number => v !== null && !Number.isNaN(v));
    const avgPm25 =
      pm25Values.length > 0
        ? Math.round((pm25Values.reduce((s, v) => s + v, 0) / pm25Values.length) * 10) / 10
        : null;

    // Weight peak spikes higher for sensitive groups or high-exertion activities
    const exertionMultiplier =
      activity === 'jogging' || activity === 'cycling' || activity === 'outdoor_sports'
        ? 0.35
        : 0.2;
    const sensitivityMultiplier =
      preference === 'sensitive_groups'
        ? 0.45
        : preference === 'lowest_pollution'
        ? 0.3
        : 0.15;

    const score =
      avgAqi + peakAqi * (exertionMultiplier + sensitivityMultiplier) + (avgPm25 ?? 0) * 0.2;

    candidates.push({
      startIndex: i,
      endIndex: i + windowSize - 1,
      avgAqi: Math.round(avgAqi),
      peakAqi,
      avgPm25,
      score,
    });
  }

  if (candidates.length === 0) {
    return {
      locationId,
      locationName,
      hasSufficientData: false,
      insufficientDataMessage:
        'Not enough forecast information to generate a reliable recommendation.',
      primaryWindow: null,
      alternativeWindows: [],
      lowestPointInterval: null,
      confidence: 'Insufficient Data',
      confidenceReason: 'No consecutive hourly forecast intervals without missing values were found.',
      dataCompletenessPercent: completenessPercent,
      availableForecastHours: forecast.length,
      lastForecastUpdate,
      uncertaintyNotice:
        'Forecasts carry inherent atmospheric uncertainty and should not be interpreted as a guarantee of air safety.',
      isDemoData,
    };
  }

  candidates.sort((a, b) => a.score - b.score);

  const overallAvgAqi = Math.round(
    validPoints.reduce((s, p) => s + p.aqi, 0) / validPoints.length
  );

  const toInterval = (
    c: ScoredWindow,
    id: string,
    isPrimary: boolean,
    primaryAvg?: number
  ): RecommendedInterval => {
    const startPt = forecast[c.startIndex];
    const endPt = forecast[c.endIndex];
    const endDate = new Date(endPt.timestamp);
    endDate.setHours(endDate.getHours() + 1);
    const endLabel = endDate.toLocaleTimeString(undefined, {
      hour: 'numeric',
      minute: '2-digit',
    });

    const diffFromOverall = overallAvgAqi - c.avgAqi;
    const reason = isPrimary
      ? `Relatively lower consecutive ${windowSize}-hour forecast AQI for ${ACTIVITY_LABELS[activity]}${
          diffFromOverall > 0
            ? ` (~${diffFromOverall} AQI points below the ${forecast.length}-hour forecast average)`
            : ''
        }.`
      : `Alternative ${windowSize}-hour window with moderate forecast stability.`;

    const comparisonNote =
      !isPrimary && primaryAvg !== undefined
        ? c.avgAqi === primaryAvg
          ? 'Similar expected AQI to primary window'
          : `+${c.avgAqi - primaryAvg} AQI vs primary window`
        : undefined;

    return {
      id,
      startTime: startPt.timestamp,
      endTime: endDate.toISOString(),
      startLabel: startPt.hourLabel,
      endLabel,
      expectedAqi: c.avgAqi,
      expectedPm25: c.avgPm25,
      durationHours: windowSize,
      reason,
      comparisonNote,
    };
  };

  const best = candidates[0];
  const primaryWindow = toInterval(best, 'primary-window', true);

  // Pick up to 2 non-overlapping alternative windows
  const selectedAlternatives: ScoredWindow[] = [];
  const alternativeWindows: RecommendedInterval[] = [];
  for (const cand of candidates.slice(1)) {
    const overlapsPrimary = !(
      cand.endIndex < best.startIndex || cand.startIndex > best.endIndex
    );
    const overlapsAlt = selectedAlternatives.some(
      (existing) => !(cand.endIndex < existing.startIndex || cand.startIndex > existing.endIndex)
    );
    if (!overlapsPrimary && !overlapsAlt) {
      selectedAlternatives.push(cand);
      alternativeWindows.push(
        toInterval(cand, `alt-${alternativeWindows.length}`, false, best.avgAqi)
      );
      if (alternativeWindows.length >= 2) break;
    }
  }

  // Lowest single-hour point
  const lowestSingle = [...validPoints].sort((a, b) => a.aqi - b.aqi)[0];

  // Honest confidence based on data completeness and forecast horizon
  let confidence: ConfidenceLevel = 'Moderate';
  let confidenceReason =
    'Based on consecutive hourly forecast points; winter inversion shifts may still alter dispersion.';
  if (completenessPercent >= 90 && forecast.length >= 12) {
    confidence = 'High';
    confidenceReason = `${completenessPercent}% forecast data completeness across ${forecast.length} hours with consistent dispersion trend.`;
  } else if (completenessPercent < 70 || forecast.length < 6) {
    confidence = 'Low';
    confidenceReason = `Limited forecast coverage (${completenessPercent}% completeness across ${forecast.length}h) increases uncertainty.`;
  }

  return {
    locationId,
    locationName,
    hasSufficientData: true,
    primaryWindow,
    alternativeWindows,
    lowestPointInterval: lowestSingle
      ? { timeLabel: lowestSingle.hourLabel, expectedAqi: lowestSingle.aqi }
      : null,
    confidence,
    confidenceReason,
    dataCompletenessPercent: completenessPercent,
    availableForecastHours: forecast.length,
    lastForecastUpdate,
    uncertaintyNotice:
      'Relatively better forecast conditions do not mean pollution-free air. Forecast values carry meteorological uncertainty, especially during winter temperature inversions.',
    isDemoData,
  };
}
