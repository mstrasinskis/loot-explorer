import { GoogleGenAI } from "@google/genai";
import { useUserStore } from "../store";
import { db } from "../db";
import { DEFAULT_RECOGNITION_MODEL } from "../aiModels";
import { calculateRequestCostInCents } from "../utils/aiUtils";

export interface GeminiDetectedItem {
  box_2d: [number, number, number, number];
  name: string;
  description: string;
  size: "XS" | "S" | "M" | "L" | "XL";
  tags: string[];
  color: string;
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

const GEMINI_SIZE_VALUES = ["XS", "S", "M", "L", "XL"] as const;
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
          color: { type: "string" },
          material: { type: "string", enum: GEMINI_MATERIAL_VALUES },
          weight: { type: "number" },
          purchasePrice: { type: "number" },
        },
      },
    },
  },
} as const;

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

  // Basic validation for base64 string
  if (!base64Image.startsWith("data:image/")) {
    throw new Error("Invalid image format. Expected a base64 data URL.");
  }

  // Extract pure base64 and mime type
  const [header, data] = base64Image.split(",");
  const mimeType = header.match(/:(.*?);/)?.[1] || "image/jpeg";

  // Initialize the new GoogleGenAI client
  const ai = new GoogleGenAI({ apiKey: secretKey });

  const prompt = `You are a precise object detection assistant for collecting user belongings.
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
- color: The single lowercase most dominant color of the item. Use "transparent" for clear items, and "silver" or "gold" for metals. If the item is strictly black and white, output "black and white". If it has three or more distinct colors or a complex pattern, output "multicolor".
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

    const result = JSON.parse(cleanJson);

    return {
      items: result.items as GeminiDetectedItem[],
      totalTokenCount: response.usageMetadata?.totalTokenCount || 0,
      totalCents: cents,
    };
  } catch (error) {
    console.error("Gemini API Error:", error);
    throw new Error(
      "Failed to analyze image with Gemini. Check your API key and connection.",
    );
  }
};
