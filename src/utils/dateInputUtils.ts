export const getTodayDateInputValue = (): string => {
  const now = new Date();
  const timezoneAdjustedNow = new Date(now.getTime() - now.getTimezoneOffset() * 60_000);
  return timezoneAdjustedNow.toISOString().split('T')[0];
};
