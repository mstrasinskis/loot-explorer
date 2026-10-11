const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });

/** A `YYYY-MM-DD` day as a local date, so that the formatter does not shift it by the time zone. */
const localDate = (day: string): Date => {
  const [year = 0, month = 1, date = 1] = day.split('-').map(Number);
  return new Date(year, month - 1, date);
};

/** A `YYYY-MM-DD` day in the user's locale, such as "Aug 14, 2026". */
export const formatDay = (day: string): string => dateFormat.format(localDate(day));
