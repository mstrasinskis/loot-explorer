import { GoogleGenerativeAI } from '@google/generative-ai';
import { useUserStore } from '../store';

export interface GeminiDetectedItem {
  box_2d: [number, number, number, number];
  name: string;
  tags: string[];
  color: string;
  material: 'plastic' | 'metal' | 'glass' | 'wood' | 'leather' | 'denim' | 'cotton' | 'canvas' | 'synthetic' | 'mixed';
}

export interface GeminiResponse {
  items: GeminiDetectedItem[];
}

/**
 * Service to interact with Google Gemini 1.5 Flash Lite
 */
export const analyzeImage = async (base64Image: string): Promise<GeminiResponse> => {
  const { secretKey } = useUserStore.getState();

  if (!secretKey) {
    throw new Error('Gemini API Key is missing. Please set it in Settings.');
  }

  // Basic validation for base64 string and size
  // Note: Detailed dimension check happens in imageUtils, but we ensure it's a data URL
  if (!base64Image.startsWith('data:image/')) {
    throw new Error('Invalid image format. Expected a base64 data URL.');
  }

  // Extract pure base64 and mime type
  const [header, data] = base64Image.split(',');
  const mimeType = header.match(/:(.*?);/)?.[1] || 'image/jpeg';

  const genAI = new GoogleGenerativeAI(secretKey);
  
  // Using the requested lite preview model
  const model = genAI.getGenerativeModel({
    model: 'gemini-1.5-flash-lite-preview-0924', // Most common ID for the flash-lite preview
    generationConfig: {
      responseMimeType: 'application/json',
      temperature: 0.1,
    },
  });

  const prompt = `You are a precise object detection assistant for collecting user belongings.
Detect all prominent personal items in the photo.
For each item, provide exactly:
- box_2d: The bounding box as [ymin, xmin, ymax, xmax]. Use exactly the 0 to 1000 normalized scale.
- name: A name for the object. Identify the brand or model only if it is clearly visible.
- tags: An array of 2-5 lowercase keywords. Focus on category or utility. The first must be the broad category (e.g., "electronics", "apparel"). Do not add color. Avoid synonyms.
- color: The single lowercase most dominant color of the item. Use "transparent" for clear items, and "silver" or "gold" for metals. If the item is strictly black and white, output "black and white". If it has three or more distinct colors or a complex pattern, output "multicolor".
- material: The primary material of the item. You must choose exactly one from this list: ["plastic", "metal", "glass", "wood", "leather", "denim", "cotton", "canvas", "synthetic", "mixed"]. If it does not clearly fit any, output "mixed".

Return ONLY a valid JSON object with an 'items' array containing these properties. Do not include markdown formatting or explanations.`;

  try {
    const result = await model.generateContent([
      { text: prompt },
      {
        inlineData: {
          data: data,
          mimeType: mimeType,
        },
      },
    ]);

    const responseText = result.response.text();
    // Some models might still wrap in markdown blocks despite the config
    const cleanJson = responseText.replace(/```json|```/g, '').trim();
    return JSON.parse(cleanJson) as GeminiResponse;
  } catch (error) {
    console.error('Gemini API Error:', error);
    throw new Error('Failed to analyze image with Gemini. Check your API key and connection.');
  }
};
