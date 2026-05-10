export const DEFAULT_RECOGNITION_MODEL = 'gemini-3.1-flash-lite-preview' as const;

export const GEMINI_RECOGNITION_MODELS = [
  { value: 'gemini-3.1-pro-preview', label: 'Gemini 3.1 Pro Preview' },
  { value: 'gemini-3.1-flash-lite-preview', label: 'Gemini 3.1 Flash-Lite Preview' },
  { value: 'gemini-3-flash-preview', label: 'Gemini 3 Flash Preview' },
  { value: 'gemini-2.5-flash', label: 'Gemini 2.5 Flash' },
] as const;

export type RecognitionModel = (typeof GEMINI_RECOGNITION_MODELS)[number]['value'];

type ModelRateTier = {
  maxPromptTokens?: number;
  inputUsdPerMillion: number;
  cacheUsdPerMillion: number;
  outputUsdPerMillion: number;
};

type TokenCostRates = {
  inputCentsPerToken: number;
  cacheCentsPerToken: number;
  outputCentsPerToken: number;
};

const MODEL_RATE_TIERS: Record<RecognitionModel, ModelRateTier[]> = {
  'gemini-3.1-pro-preview': [
    {
      maxPromptTokens: 200_000,
      inputUsdPerMillion: 2.0,
      cacheUsdPerMillion: 0.2,
      outputUsdPerMillion: 12.0,
    },
    {
      inputUsdPerMillion: 4.0,
      cacheUsdPerMillion: 0.4,
      outputUsdPerMillion: 18.0,
    },
  ],
  'gemini-3.1-flash-lite-preview': [
    {
      inputUsdPerMillion: 0.25,
      cacheUsdPerMillion: 0.025,
      outputUsdPerMillion: 1.5,
    },
  ],
  'gemini-3-flash-preview': [
    {
      inputUsdPerMillion: 0.5,
      cacheUsdPerMillion: 0.05,
      outputUsdPerMillion: 3.0,
    },
  ],
  'gemini-2.5-flash': [
    {
      inputUsdPerMillion: 0.3,
      cacheUsdPerMillion: 0.03,
      outputUsdPerMillion: 2.5,
    },
  ],
};

const usdPerMillionToCentsPerToken = (usdPerMillion: number): number => {
  return (usdPerMillion * 100) / 1_000_000;
};

export const getRecognitionModelRates = (
  model: RecognitionModel,
  promptTokenCount: number,
): TokenCostRates => {
  const tiers = MODEL_RATE_TIERS[model];
  const normalizedPromptTokens = Number.isFinite(promptTokenCount)
    ? Math.max(0, promptTokenCount)
    : 0;

  const selectedTier = tiers.find(
    (tier) =>
      typeof tier.maxPromptTokens !== 'number' || normalizedPromptTokens <= tier.maxPromptTokens,
  );

  if (!selectedTier) throw new Error('Unknown model: ' + model);

  return {
    inputCentsPerToken: usdPerMillionToCentsPerToken(selectedTier.inputUsdPerMillion),
    cacheCentsPerToken: usdPerMillionToCentsPerToken(selectedTier.cacheUsdPerMillion),
    outputCentsPerToken: usdPerMillionToCentsPerToken(selectedTier.outputUsdPerMillion),
  };
};
