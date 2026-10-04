import { useUserStore } from '../store';
import { rejectAccountToken } from './authState';
import type { components } from './schema.gen';

export type ErrorCode = components['schemas']['ErrorDetail']['code'];
type ErrorResponse = components['schemas']['ErrorResponse'];

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '';

export const SERVER_UNREACHABLE_MESSAGE =
  "Can't reach the Loot Explorer server. Check your connection and try again.";

// Keyed by the generated union, so a new backend code fails `tsc` until it is listed here, and
// the features decide whether it needs a text of its own.
const ERROR_CODES: Record<ErrorCode, true> = {
  invalid_request: true,
  unauthorized: true,
  forbidden: true,
  invalid_signup_password: true,
  not_found: true,
  unsupported_image: true,
  image_too_large: true,
  sensitive_content: true,
  low_confidence: true,
  unsupported_content: true,
  invalid_model_output: true,
  call_limit_exceeded: true,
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
  readonly requestId: string | null;

  constructor(path: string, response: Response, body: unknown) {
    const error = isErrorResponse(body) ? body : null;
    super(`${path} answered ${response.status} ${error?.error.code ?? 'without an API error'}`);
    this.name = 'ApiRequestError';
    this.status = response.status;
    this.code = error?.error.code ?? null;
    this.apiMessage = error?.error.message ?? null;
    this.requestId = response.headers.get('X-Request-ID');
  }
}

/** No response arrived: the server is down or unreachable, or the browser refused the request. */
export class ServerUnreachableError extends Error {
  constructor(options: ErrorOptions) {
    super('No response from the Loot Explorer server', options);
    this.name = 'ServerUnreachableError';
  }
}

// Every failed request gets its one console line here, with the request ID when there is one, so
// that the features only word it for the user.
const logged = (error: ApiRequestError | ServerUnreachableError) => {
  if (error instanceof ApiRequestError) {
    console.error(error.message, { apiMessage: error.apiMessage, requestId: error.requestId });
  } else {
    console.error(error.message, error.cause);
  }
  return error;
};

/**
 * The text to show the user for a failed request. `messages` holds the feature's own texts for
 * some codes, and `fallback` covers the other codes and a response without an API error. No
 * response at all gets the server message. Pure, so a component may call it while rendering.
 */
export const userMessage = (
  error: unknown,
  fallback: string,
  messages: Partial<Record<ErrorCode, string>> = {},
): string => {
  if (error instanceof ApiRequestError) {
    return (error.code === null ? undefined : messages[error.code]) ?? fallback;
  }
  return error instanceof ServerUnreachableError ? SERVER_UNREACHABLE_MESSAGE : fallback;
};

type ApiRequestOptions = {
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE';
  body?: FormData;
  /** Sent as the JSON body instead of `body`. */
  json?: unknown;
  signal?: AbortSignal;
  /** Sent instead of the stored token, or null for none. A 401 then leaves the stored token alone. */
  token?: string | null;
};

// fetch() and the body reads reject with a TypeError when no response arrives, which includes a
// CORS refusal.
const withUnreachableError = async <T>(read: () => Promise<T>): Promise<T> => {
  try {
    return await read();
  } catch (error) {
    throw error instanceof TypeError ? logged(new ServerUnreachableError({ cause: error })) : error;
  }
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

/** Send a request with the client header and the account token. Only a success returns. */
const send = async (path: string, options: ApiRequestOptions): Promise<Response> => {
  const { token: explicitToken, json, body, ...init } = options;
  const token = explicitToken === undefined ? useUserStore.getState().accountToken : explicitToken;
  const headers: Record<string, string> = { 'X-Requested-With': 'loot-explorer' };
  if (token !== null) headers.Authorization = `Bearer ${token}`;
  if (json !== undefined) headers['Content-Type'] = 'application/json';

  const response = await withUnreachableError(() =>
    fetch(`${API_BASE_URL}${path}`, {
      ...init,
      body: json === undefined ? body : JSON.stringify(json),
      headers,
    }),
  );
  if (response.ok) return response;

  const errorBody = await withUnreachableError(() => readJson(response));
  if (response.status === 401 && explicitToken === undefined && token !== null) {
    rejectAccountToken(token);
  }
  throw logged(new ApiRequestError(path, response, errorBody));
};

/**
 * Send a request to the API and return the JSON body, which the contract in `openapi.json`
 * describes. A 204 returns undefined.
 */
export const apiRequest = async <T>(path: string, options: ApiRequestOptions = {}): Promise<T> => {
  const response = await send(path, options);
  if (response.status === 204) return undefined as T;

  const body = await withUnreachableError(() => readJson(response));
  if (body === undefined) throw logged(new ApiRequestError(path, response, body));
  return body as T;
};

/** Send a request to the API and return the body as a blob, such as a photo. */
export const apiRequestBlob = async (
  path: string,
  options: ApiRequestOptions = {},
): Promise<Blob> => {
  const response = await send(path, options);
  return withUnreachableError(() => response.blob());
};
