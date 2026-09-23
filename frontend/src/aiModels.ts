export const DEFAULT_RECOGNITION_MODEL = 'google/gemini-3.5-flash-lite' as const;

export const RECOGNITION_MODEL_IDS = [
  'openai/gpt-6-luna',
  'deepseek/deepseek-v4.1-flash',
  'google/gemini-3.8-flash',
  'google/gemini-3.7-flash',
  'google/gemini-3.5-flash-lite',
  'openai/gpt-5.6-luna',
  'openai/gpt-5.6-terra',
  'openai/gpt-5.6-sol',
  'x-ai/grok-4.5',
  'google/gemini-3.1-flash-image',
  'openai/gpt-5.5',
  'anthropic/claude-opus-4.7',
  'google/gemma-4-31b-it',
  'openai/gpt-5.4-nano',
  'openai/gpt-5.4-mini',
  'openai/gpt-5.4',
  'openai/gpt-5.2-codex',
  'openai/gpt-5.2',
  'anthropic/claude-haiku-4.5',
  'google/gemini-2.5-flash-image',
  'openai/gpt-5-mini',
  'openai/gpt-5-nano',
  'google/gemini-2.5-flash-lite',
  'google/gemini-2.5-flash',
  'openai/gpt-4.1-mini',
  'openai/gpt-4.1-nano',
  'openai/gpt-4o-2024-11-20',
  'openai/gpt-4o-mini',
  'openai/gpt-4o',
] as const;

export type RecognitionModel = (typeof RECOGNITION_MODEL_IDS)[number];

export const RECOGNITION_MODELS = RECOGNITION_MODEL_IDS.map((model) => ({
  value: model,
  label: model,
}));

const recognitionModelIds = new Set<string>(RECOGNITION_MODEL_IDS);

const recognitionModelsWithTemperature = new Set<RecognitionModel>([
  'deepseek/deepseek-v4.1-flash',
  'google/gemini-3.8-flash',
  'google/gemini-3.7-flash',
  'google/gemini-3.5-flash-lite',
  'x-ai/grok-4.5',
  'google/gemini-3.1-flash-image',
  'google/gemma-4-31b-it',
  'anthropic/claude-haiku-4.5',
  'google/gemini-2.5-flash-image',
  'google/gemini-2.5-flash-lite',
  'google/gemini-2.5-flash',
  'openai/gpt-4.1-mini',
  'openai/gpt-4.1-nano',
  'openai/gpt-4o-2024-11-20',
  'openai/gpt-4o-mini',
  'openai/gpt-4o',
]);

export const isRecognitionModel = (value: unknown): value is RecognitionModel => {
  return typeof value === 'string' && recognitionModelIds.has(value);
};

export const supportsRecognitionTemperature = (model: RecognitionModel): boolean => {
  return recognitionModelsWithTemperature.has(model);
};
