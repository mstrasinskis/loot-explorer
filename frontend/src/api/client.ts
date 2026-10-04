import { useUserStore } from '../store';
import { rejectAccountToken } from './authState';
import { ApiRequestError, ServerUnreachableError } from './errors';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '';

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
