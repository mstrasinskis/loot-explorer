import { GoogleGenAI } from '@google/genai';
import { db } from '../db';
import { DEFAULT_RECOGNITION_MODEL } from '../aiModels';
import { useUserStore } from '../store';
import { calculateRequestCostInCents } from '../utils/aiUtils';
import {
  GEMINI_IMAGE_DATA_URL_PATTERN,
  GEMINI_INVALID_RESPONSE_ERROR_MESSAGE,
  GEMINI_MAX_IMAGE_BYTES,
  GEMINI_SUPPORTED_IMAGE_TYPES,
  GEMINI_USER_VISIBLE_ERROR_MESSAGES,
} from './gemini/constants';
import { buildGeminiPrompt } from './gemini/prompt';
import { GEMINI_RESPONSE_JSON_SCHEMA } from './gemini/schema';
import type { GeminiModelResponse, GeminiResponse } from './gemini/types';
import {
  getBase64ByteLength,
  getCandidateSafetyMessage,
  getPromptFeedbackSafetyMessage,
  getSafetyBlockMessage,
  parseGeminiResponse,
} from './gemini/validation';

export type { GeminiDetectedItem, GeminiResponse, ItemVolumeEstimate } from './gemini/types';

/**
 * Service to interact with Google Gemini using the new @google/genai SDK
 */
export const analyzeImage = async (base64Image: string): Promise<GeminiResponse> => {
  const { secretKey, recognitionModel } = useUserStore.getState();
  const selectedModel = recognitionModel || DEFAULT_RECOGNITION_MODEL;

  if (!secretKey) {
    throw new Error('Gemini API Key is missing. Please set it in Settings.');
  }

  const imageMatch = base64Image.match(GEMINI_IMAGE_DATA_URL_PATTERN);
  if (!imageMatch) {
    throw new Error('Use a JPEG, PNG, WebP, or HEIC photo to analyze belongings.');
  }

  const [, mimeType, data] = imageMatch;
  if (!GEMINI_SUPPORTED_IMAGE_TYPES.has(mimeType)) {
    throw new Error('Use a JPEG, PNG, WebP, or HEIC photo to analyze belongings.');
  }

  if (getBase64ByteLength(data) > GEMINI_MAX_IMAGE_BYTES) {
    throw new Error('This photo is too large to analyze safely. Retake it or use a smaller image.');
  }

  const ai = new GoogleGenAI({ apiKey: secretKey });
  const prompt = buildGeminiPrompt();

  const requestPayload = {
    model: selectedModel,
    contents: [
      {
        inlineData: {
          data,
          mimeType,
        },
      },
      { text: prompt },
    ],
    config: {
      responseMimeType: 'application/json',
      responseJsonSchema: GEMINI_RESPONSE_JSON_SCHEMA,
      temperature: 0.1,
      thinkingConfig: {
        includeThoughts: false,
      },
    },
  };

  try {
    const response = await ai.models.generateContent(requestPayload);
    const promptFeedbackSafetyMessage = getPromptFeedbackSafetyMessage(response.promptFeedback);
    if (promptFeedbackSafetyMessage) {
      throw new Error(promptFeedbackSafetyMessage);
    }

    const candidateSafetyMessage = getCandidateSafetyMessage(response.candidates);
    if (candidateSafetyMessage) {
      throw new Error(candidateSafetyMessage);
    }

    const responseText = response.text || '';
    const cleanJson = responseText.replace(/```json|```/g, '').trim();
    const usageMetadata = (response.usageMetadata ?? null) as Record<string, unknown> | null;
    const requestSize = JSON.stringify(requestPayload).length;
    const responseRecord = JSON.stringify({ text: responseText });
    const cents = calculateRequestCostInCents(usageMetadata ?? {}, selectedModel);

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
      throw new Error(GEMINI_INVALID_RESPONSE_ERROR_MESSAGE);
    }

    let parsedResponse: GeminiModelResponse;
    try {
      parsedResponse = parseGeminiResponse(JSON.parse(cleanJson));
    } catch (parseError) {
      console.error('Gemini response validation error:', parseError);
      throw new Error(GEMINI_INVALID_RESPONSE_ERROR_MESSAGE);
    }

    if (parsedResponse.safetyBlock) {
      throw new Error(getSafetyBlockMessage(parsedResponse.safetyBlock));
    }

    if (import.meta.env.DEV) {
      console.group(`[Gemini] ${parsedResponse.items.length} item(s) detected — ${selectedModel}`);
      console.table(
        parsedResponse.items.map((item) => ({
          name: item.name,
          category: item.category,
          size: item.size,
          color: item.color,
          material: item.material,
          orientation: item.orientation ?? '—',
          'weight (kg)': item.weight,
          'price ($)': item.purchasePrice,
          tags: item.tags.join(', '),
        })),
      );
      console.groupEnd();
    }

    return {
      items: parsedResponse.items,
      totalTokenCount: response.usageMetadata?.totalTokenCount || 0,
      totalCents: cents,
    };
  } catch (error) {
    if (error instanceof Error && GEMINI_USER_VISIBLE_ERROR_MESSAGES.has(error.message)) {
      throw error;
    }

    console.error('Gemini API Error:', error);
    throw new Error('Failed to analyze image with Gemini. Check your API key and connection.');
  }
};
