import { OpenRouter } from '@openrouter/sdk';
import { DEFAULT_RECOGNITION_MODEL, supportsRecognitionTemperature } from '../../../aiModels';
import { db } from '../../../db';
import { useUserStore } from '../../../store';
import {
  RECOGNITION_IMAGE_DATA_URL_PATTERN,
  RECOGNITION_INVALID_RESPONSE_ERROR_MESSAGE,
  RECOGNITION_MAX_IMAGE_BYTES,
  RECOGNITION_SENSITIVE_IMAGE_ERROR_MESSAGE,
  RECOGNITION_SUPPORTED_IMAGE_TYPES,
  RECOGNITION_USER_VISIBLE_ERROR_MESSAGES,
} from './recognition/constants';
import { buildRecognitionPrompt } from './recognition/prompt';
import { RECOGNITION_RESPONSE_JSON_SCHEMA } from './recognition/schema';
import type { RecognitionModelResponse, RecognitionResponse } from './recognition/types';
import {
  getBase64ByteLength,
  getSafetyBlockMessage,
  parseRecognitionResponse,
} from './recognition/validation';

export type { DetectedItem, ItemVolumeEstimate, RecognitionResponse } from './recognition/types';

const roundCents = (usd: number): number => Math.round(usd * 100 * 1_000_000) / 1_000_000;

const getResponseText = (content: unknown): string => {
  if (typeof content === 'string') return content;
  if (!Array.isArray(content)) return '';

  return content
    .map((part) => {
      if (typeof part !== 'object' || part === null || !('text' in part)) return '';
      return typeof part.text === 'string' ? part.text : '';
    })
    .join('');
};

export const analyzeImage = async (base64Image: string): Promise<RecognitionResponse> => {
  const { openRouterApiKey, recognitionModel } = useUserStore.getState();
  const selectedModel = recognitionModel || DEFAULT_RECOGNITION_MODEL;

  if (!openRouterApiKey) {
    throw new Error('OpenRouter API Key is missing. Please set it in Settings.');
  }

  const imageMatch = base64Image.match(RECOGNITION_IMAGE_DATA_URL_PATTERN);
  if (!imageMatch) {
    throw new Error('Use a JPEG, PNG, WebP, or GIF photo to analyze belongings.');
  }

  const [, mimeType, data] = imageMatch;
  if (!RECOGNITION_SUPPORTED_IMAGE_TYPES.has(mimeType)) {
    throw new Error('Use a JPEG, PNG, WebP, or GIF photo to analyze belongings.');
  }

  if (getBase64ByteLength(data) > RECOGNITION_MAX_IMAGE_BYTES) {
    throw new Error('This photo is too large to analyze safely. Retake it or use a smaller image.');
  }

  const prompt = buildRecognitionPrompt();
  const openRouter = new OpenRouter({
    apiKey: openRouterApiKey,
    appTitle: 'Saccus',
  });

  try {
    const response = await openRouter.chat.send({
      chatRequest: {
        stream: false,
        model: selectedModel,
        messages: [
          {
            role: 'user',
            content: [
              { type: 'text', text: prompt },
              {
                type: 'image_url',
                imageUrl: { url: base64Image, detail: 'high' },
              },
            ],
          },
        ],
        provider: { requireParameters: true },
        responseFormat: {
          type: 'json_schema',
          jsonSchema: {
            name: 'inventory_photo_analysis',
            strict: true,
            schema: RECOGNITION_RESPONSE_JSON_SCHEMA,
          },
        },
        ...(supportsRecognitionTemperature(selectedModel) ? { temperature: 0 } : {}),
      },
    });

    if (!('choices' in response)) {
      throw new Error(RECOGNITION_INVALID_RESPONSE_ERROR_MESSAGE);
    }

    const firstChoice = response.choices[0];
    if (firstChoice?.message.refusal || firstChoice?.finishReason === 'content_filter') {
      throw new Error(RECOGNITION_SENSITIVE_IMAGE_ERROR_MESSAGE);
    }

    const responseText = getResponseText(firstChoice?.message.content);
    const cleanJson = responseText.replace(/```json|```/g, '').trim();
    const usageMetadata = response.usage
      ? (JSON.parse(JSON.stringify(response.usage)) as Record<string, unknown>)
      : null;
    const requestSize = JSON.stringify({
      model: selectedModel,
      prompt,
      image: base64Image,
    }).length;
    const responseRecord = JSON.stringify({
      id: response.id,
      model: response.model,
      text: responseText,
    });
    const cents = roundCents(response.usage?.cost ?? 0);

    try {
      await db['ai-requests'].add({
        timestamp: Date.now(),
        type: 'recognition',
        model: selectedModel,
        requestSize,
        response: responseRecord,
        tokens: usageMetadata,
        cents,
      });
    } catch (dbError) {
      console.warn('Failed to store AI request metadata:', dbError);
    }

    if (!cleanJson) {
      throw new Error(RECOGNITION_INVALID_RESPONSE_ERROR_MESSAGE);
    }

    let parsedResponse: RecognitionModelResponse;
    try {
      parsedResponse = parseRecognitionResponse(JSON.parse(cleanJson));
    } catch (parseError) {
      console.error('Recognition response validation error:', parseError);
      throw new Error(RECOGNITION_INVALID_RESPONSE_ERROR_MESSAGE);
    }

    if (parsedResponse.safetyBlock) {
      throw new Error(getSafetyBlockMessage(parsedResponse.safetyBlock));
    }

    if (import.meta.env.DEV) {
      console.group(
        `[OpenRouter] ${parsedResponse.items.length} item(s) detected — ${selectedModel}`,
      );
      console.table(parsedResponse.items);
      console.groupEnd();
    }

    return {
      items: parsedResponse.items,
      totalTokenCount: response.usage?.totalTokens ?? 0,
      totalCents: cents,
    };
  } catch (error) {
    if (error instanceof Error && RECOGNITION_USER_VISIBLE_ERROR_MESSAGES.has(error.message)) {
      throw error;
    }

    console.error('OpenRouter API Error:', error);
    throw new Error('Failed to analyze image with OpenRouter. Check your API key and connection.');
  }
};
