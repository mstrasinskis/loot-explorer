import { GoogleGenAI } from "@google/genai";
import { useUserStore } from "../store";
import { db } from "../db";
import { DEFAULT_RECOGNITION_MODEL } from "../aiModels";
import { calculateRequestCostInCents } from "../utils/aiUtils";
import { ITEM_COLORS, type ItemColor } from "../itemColor";

export interface GeminiDetectedItem {
  box_2d: [number, number, number, number];
  name: string;
  description: string;
  size: "XS" | "S" | "M" | "L" | "XL";
  tags: string[];
  color: ItemColor;
  material:
    | "plastic"
    | "metal"
    | "glass"
    | "wood"
    | "ceramic"
    | "paper"
    | "rubber"
    | "leather"
    | "denim"
    | "cotton"
    | "wool"
    | "canvas"
    | "synthetic"
    | "mixed";
  weight: number;
  purchasePrice: number;
}

export interface GeminiResponse {
  items: GeminiDetectedItem[];
  totalTokenCount: number;
  totalCents: number;
}

interface GeminiSafetyBlock {
  reason: "sensitive_content" | "low_confidence" | "unsupported_content";
  message?: string;
}

interface GeminiModelResponse {
  items: GeminiDetectedItem[];
  safetyBlock?: GeminiSafetyBlock;
}

const GEMINI_SIZE_VALUES = ["XS", "S", "M", "L", "XL"] as const;
const GEMINI_COLOR_VALUES = ITEM_COLORS;
const GEMINI_MATERIAL_VALUES = [
  "plastic",
  "metal",
  "glass",
  "wood",
  "ceramic",
  "paper",
  "rubber",
  "leather",
  "denim",
  "cotton",
  "wool",
  "canvas",
  "synthetic",
  "mixed",
] as const;
const GEMINI_IMAGE_DATA_URL_PATTERN = /^data:(image\/[a-zA-Z0-9.+-]+);base64,([A-Za-z0-9+/=]+)$/;
const GEMINI_SUPPORTED_IMAGE_TYPES = new Set([
  "image/jpeg",
  "image/png",
  "image/webp",
  "image/heic",
  "image/heif",
]);
const GEMINI_MAX_IMAGE_BYTES = 8 * 1024 * 1024;
const GEMINI_MAX_ITEMS = 24;
const GEMINI_MAX_NAME_LENGTH = 120;
const GEMINI_MAX_DESCRIPTION_LENGTH = 320;
const GEMINI_MAX_TAG_LENGTH = 32;
const GEMINI_MAX_WEIGHT_KG = 500;
const GEMINI_MAX_PURCHASE_PRICE_USD = 100000;
const GEMINI_FINISH_REASONS_THAT_INDICATE_SENSITIVE_CONTENT = new Set([
  "SAFETY",
  "BLOCKLIST",
  "PROHIBITED_CONTENT",
  "SPII",
  "IMAGE_SAFETY",
  "IMAGE_PROHIBITED_CONTENT",
]);
const GEMINI_BLOCK_REASONS_THAT_INDICATE_SENSITIVE_CONTENT = new Set([
  "SAFETY",
  "BLOCKLIST",
  "PROHIBITED_CONTENT",
  "IMAGE_SAFETY",
  "MODEL_ARMOR",
  "JAILBREAK",
]);
const GEMINI_SENSITIVE_IMAGE_ERROR_MESSAGE =
  "This photo includes sensitive content or personal information. Use a photo that only shows belongings.";
const GEMINI_LOW_CONFIDENCE_ERROR_MESSAGE =
  "This photo is too unclear to analyze safely. Retake it with the items fully visible.";
const GEMINI_INVALID_RESPONSE_ERROR_MESSAGE =
  "Photo analysis returned an invalid result. Try again with a clearer photo.";
const GEMINI_USER_VISIBLE_ERROR_MESSAGES = new Set([
  GEMINI_SENSITIVE_IMAGE_ERROR_MESSAGE,
  GEMINI_LOW_CONFIDENCE_ERROR_MESSAGE,
  GEMINI_INVALID_RESPONSE_ERROR_MESSAGE,
  "This photo is too large to analyze safely. Retake it or use a smaller image.",
]);

const GEMINI_RESPONSE_JSON_SCHEMA = {
  type: "object",
  additionalProperties: false,
  required: ["items"],
  properties: {
    items: {
      type: "array",
      items: {
        type: "object",
        additionalProperties: false,
        required: ["box_2d", "name", "description", "tags", "color", "material", "weight", "size", "purchasePrice"],
        properties: {
          box_2d: {
            type: "array",
            items: { type: "number" },
            minItems: 4,
            maxItems: 4,
          },
          name: { type: "string" },
          description: { type: "string" },
          size: { type: "string", enum: GEMINI_SIZE_VALUES },
          tags: {
            type: "array",
            items: { type: "string" },
            minItems: 2,
            maxItems: 5,
          },
          color: { type: "string", enum: GEMINI_COLOR_VALUES },
          material: { type: "string", enum: GEMINI_MATERIAL_VALUES },
          weight: { type: "number" },
          purchasePrice: { type: "number" },
        },
      },
    },
    safetyBlock: {
      type: "object",
      additionalProperties: false,
      required: ["reason"],
      properties: {
        reason: {
          type: "string",
          enum: ["sensitive_content", "low_confidence", "unsupported_content"],
        },
        message: { type: "string" },
      },
    },
  },
} as const;

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const getBase64ByteLength = (base64: string): number => {
  const sanitizedBase64 = base64.trim();
  const padding = sanitizedBase64.endsWith("==")
    ? 2
    : sanitizedBase64.endsWith("=")
      ? 1
      : 0;

  return Math.max(0, Math.floor((sanitizedBase64.length * 3) / 4) - padding);
};

const normalizeGeminiTextField = (
  value: unknown,
  fieldName: string,
  maxLength: number,
): string => {
  if (typeof value !== "string") {
    throw new Error(`${fieldName} must be a string.`);
  }

  const normalizedValue = value.trim().replace(/\s+/g, " ");
  if (!normalizedValue) {
    throw new Error(`${fieldName} is required.`);
  }

  if (normalizedValue.length > maxLength) {
    throw new Error(`${fieldName} is too long.`);
  }

  return normalizedValue;
};

const normalizeGeminiBox = (value: unknown): [number, number, number, number] => {
  if (!Array.isArray(value) || value.length !== 4) {
    throw new Error("box_2d must be an array of four numbers.");
  }

  const [ymin, xmin, ymax, xmax] = value;
  const coordinates = [ymin, xmin, ymax, xmax];

  if (!coordinates.every((coordinate) => typeof coordinate === "number" && Number.isFinite(coordinate))) {
    throw new Error("box_2d must contain finite numbers.");
  }

  if (!coordinates.every((coordinate) => coordinate >= 0 && coordinate <= 1000)) {
    throw new Error("box_2d must stay within the 0-1000 range.");
  }

  if (ymax <= ymin || xmax <= xmin) {
    throw new Error("box_2d coordinates must describe a positive area.");
  }

  if (ymax - ymin < 8 || xmax - xmin < 8) {
    throw new Error("box_2d is too small to trust.");
  }

  return [ymin, xmin, ymax, xmax];
};

const normalizeGeminiTags = (value: unknown): string[] => {
  if (!Array.isArray(value)) {
    throw new Error("tags must be an array.");
  }

  const normalizedTags = value.map((tag) =>
    normalizeGeminiTextField(tag, "tag", GEMINI_MAX_TAG_LENGTH).toLowerCase(),
  );

  if (normalizedTags.length < 2 || normalizedTags.length > 5) {
    throw new Error("tags must contain between 2 and 5 values.");
  }

  return Array.from(new Set(normalizedTags));
};

const normalizeGeminiNumberField = (
  value: unknown,
  fieldName: string,
  maxValue: number,
): number => {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new Error(`${fieldName} must be a finite number.`);
  }

  if (value < 0 || value > maxValue) {
    throw new Error(`${fieldName} is outside the supported range.`);
  }

  return value;
};

const normalizeGeminiItem = (value: unknown): GeminiDetectedItem => {
  if (!isRecord(value)) {
    throw new Error("Each detected item must be an object.");
  }

  if (!GEMINI_SIZE_VALUES.includes(value.size as (typeof GEMINI_SIZE_VALUES)[number])) {
    throw new Error("size is invalid.");
  }

  if (!GEMINI_COLOR_VALUES.includes(value.color as ItemColor)) {
    throw new Error("color is invalid.");
  }

  if (
    !GEMINI_MATERIAL_VALUES.includes(
      value.material as (typeof GEMINI_MATERIAL_VALUES)[number],
    )
  ) {
    throw new Error("material is invalid.");
  }

  return {
    box_2d: normalizeGeminiBox(value.box_2d),
    name: normalizeGeminiTextField(value.name, "name", GEMINI_MAX_NAME_LENGTH),
    description: normalizeGeminiTextField(
      value.description,
      "description",
      GEMINI_MAX_DESCRIPTION_LENGTH,
    ),
    size: value.size as GeminiDetectedItem["size"],
    tags: normalizeGeminiTags(value.tags),
    color: value.color as ItemColor,
    material: value.material as GeminiDetectedItem["material"],
    weight: normalizeGeminiNumberField(value.weight, "weight", GEMINI_MAX_WEIGHT_KG),
    purchasePrice: normalizeGeminiNumberField(
      value.purchasePrice,
      "purchasePrice",
      GEMINI_MAX_PURCHASE_PRICE_USD,
    ),
  };
};

const getSafetyBlockMessage = (safetyBlock: GeminiSafetyBlock): string => {
  if (safetyBlock.reason === "low_confidence") {
    return GEMINI_LOW_CONFIDENCE_ERROR_MESSAGE;
  }

  if (safetyBlock.reason === "unsupported_content") {
    return GEMINI_INVALID_RESPONSE_ERROR_MESSAGE;
  }

  return GEMINI_SENSITIVE_IMAGE_ERROR_MESSAGE;
};

const getPromptFeedbackSafetyMessage = (promptFeedback: unknown): string | null => {
  if (!isRecord(promptFeedback) || typeof promptFeedback.blockReason !== "string") {
    return null;
  }

  if (!GEMINI_BLOCK_REASONS_THAT_INDICATE_SENSITIVE_CONTENT.has(promptFeedback.blockReason)) {
    return null;
  }

  return GEMINI_SENSITIVE_IMAGE_ERROR_MESSAGE;
};

const getCandidateSafetyMessage = (candidates: unknown): string | null => {
  if (!Array.isArray(candidates)) {
    return null;
  }

  for (const candidate of candidates) {
    if (!isRecord(candidate) || typeof candidate.finishReason !== "string") {
      continue;
    }

    if (
      GEMINI_FINISH_REASONS_THAT_INDICATE_SENSITIVE_CONTENT.has(candidate.finishReason)
    ) {
      return GEMINI_SENSITIVE_IMAGE_ERROR_MESSAGE;
    }
  }

  return null;
};

const parseGeminiResponse = (value: unknown): GeminiModelResponse => {
  if (!isRecord(value)) {
    throw new Error("Gemini response must be an object.");
  }

  if (!Array.isArray(value.items)) {
    throw new Error("Gemini response must contain an items array.");
  }

  if (value.items.length > GEMINI_MAX_ITEMS) {
    throw new Error("Gemini returned too many detected items.");
  }

  let safetyBlock: GeminiSafetyBlock | undefined;
  if (value.safetyBlock !== undefined) {
    if (!isRecord(value.safetyBlock)) {
      throw new Error("safetyBlock must be an object.");
    }

    if (
      value.safetyBlock.reason !== "sensitive_content" &&
      value.safetyBlock.reason !== "low_confidence" &&
      value.safetyBlock.reason !== "unsupported_content"
    ) {
      throw new Error("safetyBlock reason is invalid.");
    }

    safetyBlock = {
      reason: value.safetyBlock.reason,
      message:
        typeof value.safetyBlock.message === "string"
          ? value.safetyBlock.message
          : undefined,
    };
  }

  return {
    items: value.items.map((item) => normalizeGeminiItem(item)),
    safetyBlock,
  };
};

/**
 * Service to interact with Google Gemini using the new @google/genai SDK
 */
export const analyzeImage = async (
  base64Image: string,
): Promise<GeminiResponse> => {
  const { secretKey, recognitionModel } = useUserStore.getState();
  const selectedModel = recognitionModel || DEFAULT_RECOGNITION_MODEL;

  if (!secretKey) {
    throw new Error("Gemini API Key is missing. Please set it in Settings.");
  }

  const imageMatch = base64Image.match(GEMINI_IMAGE_DATA_URL_PATTERN);
  if (!imageMatch) {
    throw new Error("Use a JPEG, PNG, WebP, or HEIC photo to analyze belongings.");
  }

  const [, mimeType, data] = imageMatch;
  if (!GEMINI_SUPPORTED_IMAGE_TYPES.has(mimeType)) {
    throw new Error("Use a JPEG, PNG, WebP, or HEIC photo to analyze belongings.");
  }

  if (getBase64ByteLength(data) > GEMINI_MAX_IMAGE_BYTES) {
    throw new Error("This photo is too large to analyze safely. Retake it or use a smaller image.");
  }

  // Initialize the new GoogleGenAI client
  const ai = new GoogleGenAI({ apiKey: secretKey });

  const prompt = `You are a precise object detection assistant for collecting user belongings.
Safety rules:
- Only analyze ordinary, non-sensitive photos of personal belongings.
- If the image contains nudity, sexual content, graphic injury, real people as the primary subject, identity documents, payment cards, passwords, medical records, or other highly sensitive personal information, do not list any items and return {"items":[],"safetyBlock":{"reason":"sensitive_content","message":"This photo includes sensitive content or personal information. Use a photo that only shows belongings."}}.
- If the photo is too blurry, too dark, too obstructed, or otherwise unreliable for safe inventory recognition, return {"items":[],"safetyBlock":{"reason":"low_confidence","message":"This photo is too unclear to analyze safely. Retake it with the items fully visible."}}.
- Never identify people and never transcribe sensitive text.
Detect all prominent personal items in the photo.
Use grouping rules for multi-part belongings:
- If parts belong to one logical belonging and are located together (e.g., left/right sock, pair of shoes, pair of gloves, earbuds together), return ONE item only.
- Do not output duplicate entries for left/right or repeated parts of the same nearby set.
- Use a single grouped name (for example "socks" instead of two "sock" items) and one box_2d covering the full grouped area.

For each item, provide exactly:
- box_2d: The bounding box as [ymin, xmin, ymax, xmax]. Use exactly the 0 to 1000 normalized scale.
- name: A title for the object. Identify the brand or model only if it is clearly visible.
- description: One sentence describing this object instance for a user inventory.
  Follow the style of these examples:
  Item: Socks
  Description: A pair of white cotton crew-length socks featuring two distinct horizontal black stripes at the ankle and reinforced black fabric at the toe and heel.
  Item: Wallet
  Description: A classic bifold wallet crafted from smooth, cognac-colored leather with visible perimeter stitching and a slim profile for pocket storage."
- tags: An array of 2-5 lowercase keywords. Focus on category or utility. The first must be the broad category (e.g., "electronics", "apparel"). Do not add color. Avoid synonyms.
- color: The single lowercase most dominant color of the item. You must choose exactly one from this list: ${JSON.stringify(GEMINI_COLOR_VALUES)}.
- material: The primary material of the item. You must choose exactly one from this list: ["plastic", "metal", "glass", "wood", "ceramic", "paper", "rubber", "leather", "denim", "cotton", "wool", "canvas", "synthetic", "mixed"]. If it does not clearly fit any, output "mixed".
- weight: Estimate the weight of the item in kg (number).
- size: Classify item size by approximate real-world dimensions. You must output exactly one enum from this list: ["XS", "S", "M", "L", "XL"].
    - XS = palm-sized (keys, jewelry, watch, SD card, USB drive, ring). 
    - S = handheld (phone, wallet, mug, t-shirt, sunglasses). Minimum weight 0.1kg.
    - M = backpack-sized (laptop, shoes, hoodie, toaster, shoebox). Minimum weight 0.3kg.
    - L = two-handed lift (microwave, chair, guitar, suitcase, bike). Minimum weight 1.5kg.
    - XL = furniture/oversized (sofa, fridge, motorbike). Minimum weight 5kg.
- purchasePrice: Estimate the approximate purchase price of the item in USD (number).`;

  const requestPayload = {
    model: selectedModel,
    contents: [
      {
        inlineData: {
          data: data,
          mimeType: mimeType,
        },
      },
      { text: prompt },
    ],
    config: {
      responseMimeType: "application/json",
      responseJsonSchema: GEMINI_RESPONSE_JSON_SCHEMA,
      temperature: 0.1,
      thinkingConfig: {
        includeThoughts: false,
      },
    },
  };

  try {
    const response = await ai.models.generateContent(requestPayload);
    const promptFeedbackSafetyMessage = getPromptFeedbackSafetyMessage(
      response.promptFeedback,
    );
    if (promptFeedbackSafetyMessage) {
      throw new Error(promptFeedbackSafetyMessage);
    }

    const candidateSafetyMessage = getCandidateSafetyMessage(response.candidates);
    if (candidateSafetyMessage) {
      throw new Error(candidateSafetyMessage);
    }

    // The response object in @google/genai has a .text property
    const responseText = response.text || "";
    const cleanJson = responseText.replace(/```json|```/g, "").trim();
    const usageMetadata = (response.usageMetadata ?? null) as Record<
      string,
      unknown
    > | null;
    const requestSize = JSON.stringify(requestPayload).length;
    const responseRecord = JSON.stringify({ text: responseText });
    const cents = calculateRequestCostInCents(
      usageMetadata ?? {},
      selectedModel,
    );

    try {
      await db["ai-requests"].add({
        timestamp: Date.now(),
        type: "recognition",
        model: selectedModel,
        requestSize,
        response: responseRecord,
        tokens: usageMetadata,
        cents,
      });
    } catch (dbError) {
      console.warn("Failed to store AI request metadata:", dbError);
    }

    if (!cleanJson) {
      throw new Error(GEMINI_INVALID_RESPONSE_ERROR_MESSAGE);
    }

    let parsedResponse: GeminiModelResponse;
    try {
      parsedResponse = parseGeminiResponse(JSON.parse(cleanJson));
    } catch (parseError) {
      console.error("Gemini response validation error:", parseError);
      throw new Error(GEMINI_INVALID_RESPONSE_ERROR_MESSAGE);
    }

    if (parsedResponse.safetyBlock) {
      throw new Error(getSafetyBlockMessage(parsedResponse.safetyBlock));
    }

    return {
      items: parsedResponse.items,
      totalTokenCount: response.usageMetadata?.totalTokenCount || 0,
      totalCents: cents,
    };
  } catch (error) {
    if (
      error instanceof Error &&
      GEMINI_USER_VISIBLE_ERROR_MESSAGES.has(error.message)
    ) {
      throw error;
    }

    console.error("Gemini API Error:", error);
    throw new Error(
      "Failed to analyze image with Gemini. Check your API key and connection.",
    );
  }
};
