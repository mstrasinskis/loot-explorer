import { getRecognitionModelRates, type RecognitionModel } from '../aiModels';

export const calculateRequestCostInCents = (
  tokens: Record<string, unknown>,
  model: RecognitionModel,
): number => {
  const prompt = Number(tokens.promptTokenCount || 0);
  const cached = Number(tokens.cachedContentTokenCount || 0);
  const output = Number(tokens.candidatesTokenCount || 0);

  // Standard input is the total prompt minus what was served from cache
  const standardInput = Math.max(0, prompt - cached);
  const rates = getRecognitionModelRates(model, prompt);

  const total =
    standardInput * rates.inputCentsPerToken +
    cached * rates.cacheCentsPerToken +
    output * rates.outputCentsPerToken;

  // Round to 6 decimal places to avoid floating point noise
  return Math.round(total * 1000000) / 1000000;
};

export const formatCurrencty = (cents: number): string => {
  if (Math.abs(cents) >= 100) {
    return `${(cents / 100).toFixed(2)} EUR`;
  }

  return `${cents.toFixed(4)} ct`;
};
