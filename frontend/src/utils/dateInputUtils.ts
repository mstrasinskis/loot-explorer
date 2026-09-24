const DATE_INPUT_VALUE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;

export const toDateInputValue = (timestamp: number): string => {
  const date = new Date(timestamp);
  const timezoneAdjustedDate = new Date(date.getTime() - date.getTimezoneOffset() * 60_000);
  return timezoneAdjustedDate.toISOString().split('T')[0];
};

export const getTodayDateInputValue = (): string => {
  return toDateInputValue(Date.now());
};

export const parseDateInputValue = (value: string): number => {
  if (!DATE_INPUT_VALUE_PATTERN.test(value)) {
    return Number.NaN;
  }

  const [year, month, day] = value.split('-').map(Number);
  return new Date(year, month - 1, day).getTime();
};
