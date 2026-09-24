import { useUserStore } from '../store';
import { rejectAccountToken } from './authState';
import type { components } from './schema.gen';

export type ErrorCode = components['schemas']['ErrorDetail']['code'];
type ErrorResponse = components['schemas']['ErrorResponse'];
type Usage = components['schemas']['Usage'];

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '';

export const SERVER_UNREACHABLE_MESSAGE =
  "Can't reach the Saccus server. Check your connection and try again.";

// Keyed by the generated union, so a new backend code fails `tsc` until it is listed here.
const ERROR_CODES: Record<ErrorCode, true> = {
  invalid_request: true,
  unauthorized: true,
  forbidden: true,
  not_found: true,
  unsupported_image: true,
  image_too_large: true,
  sensitive_content: true,
  low_confidence: true,
  unsupported_content: true,
  invalid_model_output: true,
  provider_error: true,
  provider_timeout: true,
  not_configured: true,
};

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null;

const isErrorResponse = (body: unknown): body is ErrorResponse =>
  isRecord(body) &&
  isRecord(body.error) &&
  typeof body.error.code === 'string' &&
  Object.hasOwn(ERROR_CODES, body.error.code);

/** A response with an error status, or with a body that the API does not send. */
export class ApiRequestError extends Error {
  readonly status: number;
  /** Null when the body is not an error of the API, such as the dev proxy's empty 500. */
  readonly code: ErrorCode | null;
  /** The API's message, for developers. Never show it to the user. */
  readonly apiMessage: string | null;
  /** What the provider billed for the failed request, if anything. */
  readonly usage: Usage | null;
  readonly requestId: string | null;

  constructor(path: string, response: Response, body: unknown) {
    const error = isErrorResponse(body) ? body : null;
    super(`${path} answered ${response.status} ${error?.error.code ?? 'without an API error'}`);
    this.name = 'ApiRequestError';
    this.status = response.status;
    this.code = error?.error.code ?? null;
    this.apiMessage = error?.error.message ?? null;
    this.usage = error?.usage ?? null;
    this.requestId = response.headers.get('X-Request-ID');
  }
}

/** No response arrived: the server is down or unreachable, or the browser refused the request. */
export class ServerUnreachableError extends Error {
  constructor(options: ErrorOptions) {
    super('No response from the Saccus server', options);
    this.name = 'ServerUnreachableError';
  }
}

type ApiRequestOptions = {
  method?: 'GET' | 'POST';
  body?: FormData;
  signal?: AbortSignal;
  /** Sent instead of the stored token, or null for none. A 401 then leaves the stored token alone. */
  token?: string | null;
};

// Undefined for a body that is not JSON, which the API never sends.
const readJson = async (response: Response): Promise<unknown> => {
  const text = await response.text();
  try {
    return JSON.parse(text);
  } catch {
    return undefined;
  }
};

/**
 * Send a request to the API with the client header and the account token, and return the JSON
 * body, which the contract in `openapi.json` describes.
 */
export const apiRequest = async <T>(path: string, options: ApiRequestOptions = {}): Promise<T> => {
  const { token: explicitToken, ...init } = options;
  const token = explicitToken === undefined ? useUserStore.getState().accountToken : explicitToken;
  const headers: Record<string, string> = { 'X-Requested-With': 'saccus' };
  if (token !== null) headers.Authorization = `Bearer ${token}`;

  let response: Response;
  let body: unknown;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { ...init, headers });
    body = await readJson(response);
  } catch (error) {
    // fetch() rejects with a TypeError when no response arrives, which includes a CORS refusal.
    throw error instanceof TypeError ? new ServerUnreachableError({ cause: error }) : error;
  }

  if (response.ok && body !== undefined) return body as T;

  if (response.status === 401 && explicitToken === undefined && token !== null) {
    rejectAccountToken(token);
  }
  throw new ApiRequestError(path, response, body);
};
