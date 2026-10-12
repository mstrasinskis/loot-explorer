const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });

const DAY_MS = 24 * 60 * 60 * 1000;

/** A `YYYY-MM-DD` day as a local date, so that the formatter does not shift it by the time zone. */
const localDate = (day: string): Date => {
  const [year = 0, month = 1, date = 1] = day.split('-').map(Number);
  return new Date(year, month - 1, date);
};

/** A `YYYY-MM-DD` day in the user's locale, such as "Aug 14, 2026". */
export const formatDay = (day: string): string => dateFormat.format(localDate(day));

/** A local date as `YYYY-MM-DD`, the form the API and the date input take. */
export const isoDay = (date: Date): string =>
  [date.getFullYear(), date.getMonth() + 1, date.getDate()]
    .map((part) => String(part).padStart(2, '0'))
    .join('-');

/** The days from a moment to a `YYYY-MM-DD` day, by the local calendar: a trial's length. */
export const daysBetween = (startedAt: number, day: string): number => {
  const start = new Date(startedAt);
  start.setHours(0, 0, 0, 0);
  // Rounded, because a day across a change of daylight saving time is not 24 hours long.
  return Math.round((localDate(day).getTime() - start.getTime()) / DAY_MS);
};
