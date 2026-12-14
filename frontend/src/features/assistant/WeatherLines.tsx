import type React from 'react';
import {
  Cloud,
  CloudDrizzle,
  CloudFog,
  CloudLightning,
  CloudRain,
  CloudSnow,
  CloudSun,
  type LucideIcon,
  Sun,
} from 'lucide-react';
import type { WeatherWindow } from './assistantApi';

// The lines that an answer shows at most: a week's forecast is the reply's to tell.
const MAX_LINES = 3;

// The icon of the weather's words, which name Open-Meteo's weather codes, the first that fits
const ICONS: [RegExp, LucideIcon][] = [
  [/thunderstorm/, CloudLightning],
  [/snow/, CloudSnow],
  [/drizzle/, CloudDrizzle],
  [/rain/, CloudRain],
  [/fog/, CloudFog],
  [/partly|mainly/, CloudSun],
  [/clear/, Sun],
];

const weatherIcon = (words: string | null): LucideIcon =>
  ICONS.find(([pattern]) => words !== null && pattern.test(words))?.[1] ?? Cloud;

/** `09:00-16:00, 20:00-21:00` as `9:00–16:00, 20:00–21:00`. */
const hoursText = (hours: string): string => hours.replace(/\b0(\d):/g, '$1:').replaceAll('-', '–');

const temperatureText = ({ min, max }: WeatherWindow['temperatureC']): string => {
  if (min === max) return `${min} °C`;
  // A dash between two numbers would read as a minus.
  return min < 0 ? `${min} to ${max} °C` : `${min}–${max} °C`;
};

/** The window's day, such as `Sat`, or `Sat morning` for a part of it. */
const dayText = (window: WeatherWindow): string => {
  const [year, month, day] = window.day.split('-').map(Number);
  const weekday = new Date(year, month - 1, day).toLocaleDateString('en-US', { weekday: 'short' });
  return window.part === null ? weekday : `${weekday} ${window.part}`;
};

/** One window in words: the weather with the hours it rains or snows, the temperatures and the
 * strongest gust, such as `Light rain 9:00–16:00 · 9–12 °C · gusts 6 m/s`. */
const weatherText = (window: WeatherWindow, withDay: boolean): string => {
  const words =
    window.weather === null ? null : window.weather[0].toUpperCase() + window.weather.slice(1);
  const wet = window.precipitationHours === null ? null : hoursText(window.precipitationHours);
  const parts = [
    withDay ? dayText(window) : null,
    [words, wet].filter((part) => part !== null).join(' ') || null,
    temperatureText(window.temperatureC),
    window.windGustMaxKmh === null ? null : `gusts ${Math.round(window.windGustMaxKmh / 3.6)} m/s`,
  ];
  return parts.filter((part) => part !== null).join(' · ');
};

/** The forecast that the answer read, a line a window, above its reply (ADR-0018). */
const WeatherLines: React.FC<{ weather: WeatherWindow[] }> = ({ weather }) => {
  const shown = weather.slice(0, MAX_LINES);
  return (
    <ul
      data-test-id="assistant-weather"
      className="flex flex-col gap-1 text-sm text-muted-foreground"
    >
      {shown.map((window) => {
        const Icon = weatherIcon(window.weather);
        return (
          <li key={`${window.day} ${window.part}`} className="flex items-center gap-2">
            <Icon aria-hidden="true" className="size-4 shrink-0" />
            <span>{weatherText(window, weather.length > 1)}</span>
          </li>
        );
      })}
    </ul>
  );
};

export default WeatherLines;
