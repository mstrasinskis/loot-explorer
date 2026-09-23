export const DEFAULT_RECOGNITION_MODEL = 'google/gemini-3.5-flash-lite' as const;

export const RECOGNITION_MODEL_IDS = [
  'openai/gpt-6-luna',
  'deepseek/deepseek-v4.1-flash',
  'google/gemini-3.8-flash',
  'google/gemini-3.7-flash',
  'deepseek/deepseek-v4-pro-0813',
  'deepseek/deepseek-v4-flash-0731',
  'google/gemini-3.5-flash-lite',
  'openai/gpt-5.6-luna',
  'openai/gpt-5.6-terra',
  'openai/gpt-5.6-sol',
  'x-ai/grok-4.5',
  'google/gemini-3.1-flash-image',
  'z-ai/glm-5.2',
  'openai/gpt-5.5',
  'deepseek/deepseek-v4-pro',
  'deepseek/deepseek-v4-flash',
  'anthropic/claude-opus-4.7',
  'google/gemma-4-31b-it',
  'minimax/minimax-m2.7',
  'openai/gpt-5.4-nano',
  'openai/gpt-5.4-mini',
  'openai/gpt-5.4',
  'openai/gpt-audio',
  'openai/gpt-audio-mini',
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
  'perplexity/sonar-deep-research',
  'openai/gpt-4o-2024-11-20',
  'openai/gpt-4o-mini',
  'openai/gpt-4o',
  'anthropic/claude-3-haiku',
  'openai/gpt-3.5-turbo',
] as const;

export type RecognitionModel = (typeof RECOGNITION_MODEL_IDS)[number];

export const RECOGNITION_MODELS = RECOGNITION_MODEL_IDS.map((model) => ({
  value: model,
  label: model,
}));

const recognitionModelIds = new Set<string>(RECOGNITION_MODEL_IDS);

export const isRecognitionModel = (value: unknown): value is RecognitionModel => {
  return typeof value === 'string' && recognitionModelIds.has(value);
};
