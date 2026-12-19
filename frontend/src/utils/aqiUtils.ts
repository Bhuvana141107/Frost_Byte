import type { AqiCategory } from '../types/airQuality';
import type { DataFreshness } from '../types/station';

export interface AqiVisualMeta {
  category: AqiCategory;
  color: string;
  bgClass: string;
  textClass: string;
  borderClass: string;
  description: string;
}

export function getAqiMeta(aqi: number | null): AqiVisualMeta {
  if (aqi === null || Number.isNaN(aqi)) {
    return {
      category: 'Unavailable',
      color: '#718493',
      bgClass: 'bg-[#F7FAFC]',
      textClass: 'text-[#718493]',
      borderClass: 'border-[#E3EBF0]',
      description: 'No valid AQI observation is currently available for this station.',
    };
  }

  if (aqi <= 50) {
    return {
      category: 'Better',
      color: '#6EAA91',
      bgClass: 'bg-[#6EAA91]/12',
      textClass: 'text-[#3D7A62]',
      borderClass: 'border-[#6EAA91]/35',
      description: 'Relatively lower particulate levels compared with typical winter peaks.',
    };
  }

  if (aqi <= 100) {
    return {
      category: 'Moderate',
      color: '#C7922E',
      bgClass: 'bg-amber-50/80',
      textClass: 'text-amber-800',
      borderClass: 'border-amber-200',
      description: 'Acceptable for many people, though sensitive individuals may notice mild irritation.',
    };
  }

  if (aqi <= 150) {
    return {
      category: 'Poorer',
      color: '#D97336',
      bgClass: 'bg-orange-50/80',
      textClass: 'text-orange-800',
      borderClass: 'border-orange-200',
      description: 'Elevated winter particulate concentration; consider shorter or lower-exertion outings.',
    };
  }

  if (aqi <= 200) {
    return {
      category: 'Very Poor',
      color: '#C94A4A',
      bgClass: 'bg-red-50/80',
      textClass: 'text-red-800',
      borderClass: 'border-red-200',
      description: 'High pollution levels; prolonged outdoor exertion is generally discouraged.',
    };
  }

  return {
    category: 'Severe',
    color: '#6E5FA8',
    bgClass: 'bg-slate-100',
    textClass: 'text-[#183448]',
    borderClass: 'border-[#E3EBF0]',
    description: 'Very high particulate accumulation; outdoor physical activity should be minimized.',
  };
}

export function getFreshnessMeta(freshness: DataFreshness): {
  label: string;
  colorClass: string;
  dotClass: string;
} {
  switch (freshness) {
    case 'recent':
      return {
        label: 'Recent Sample',
        colorClass: 'text-[#3D7A62] bg-[#6EAA91]/12 border-[#6EAA91]/35',
        dotClass: 'bg-[#6EAA91]',
      };
    case 'aging':
      return {
        label: 'Aging Reading',
        colorClass: 'text-amber-800 bg-amber-50/90 border-amber-200',
        dotClass: 'bg-amber-500',
      };
    case 'stale':
      return {
        label: 'Stale Reading',
        colorClass: 'text-orange-800 bg-orange-50/90 border-orange-200',
        dotClass: 'bg-orange-500',
      };
    default:
      return {
        label: 'Unavailable',
        colorClass: 'text-[#718493] bg-[#F7FAFC] border-[#E3EBF0]',
        dotClass: 'bg-[#718493]',
      };
  }
}

export function formatTemp(tempC: number | null, unit: 'C' | 'F'): string {
  if (tempC === null) return '—';
  if (unit === 'F') {
    return `${Math.round((tempC * 9) / 5 + 32)}°F`;
  }
  return `${Math.round(tempC)}°C`;
}
