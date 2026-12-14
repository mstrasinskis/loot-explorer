import { rejectSignIn, storedSignInId } from '../features/auth/authState';
import { ApiRequestError, ServerUnreachableError } from './errors';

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
  /** A form, or a file sent as it is, such as a catalog to import. */
  body?: FormData | Blob;
  /** Sent as the JSON body instead of `body`. */
  json?: unknown;
  signal?: AbortSignal;
  /**
   * A request that needs no sign-in, as the creation of a catalog and a sign-in do. A 401 to it
   * leaves the stored sign-in alone.
   */
  withoutSignIn?: boolean;
};

// fetch() and the body reads reject with a TypeError when no response arrives.
const withUnreachableError = async <T>(read: () => Promise<T>): Promise<T> => {
  try {
    return await read();
  } catch (error) {
    throw error instanceof TypeError ? logged(new ServerUnreachableError({ cause: error })) : error;
  }
};

// Undefined for a text that is not JSON, which the API never sends.
const parseJson = (text: string): unknown => {
  try {
    return JSON.parse(text);
  } catch {
    return undefined;
  }
};

const readJson = async (response: Response): Promise<unknown> => parseJson(await response.text());

/**
 * Send a request with the client header. The browser adds the sign-in's cookie, because the API
 * shares the page's origin. Only a success returns.
 */
const send = async (path: string, options: ApiRequestOptions): Promise<Response> => {
  const { withoutSignIn = false, json, body, ...init } = options;
  const signInId = withoutSignIn ? null : storedSignInId();
  const headers: Record<string, string> = { 'X-Requested-With': 'loot-explorer' };
  if (json !== undefined) headers['Content-Type'] = 'application/json';

  const response = await withUnreachableError(() =>
    // The backend serves both the page and the API, and the dev server proxies /api.
    fetch(path, {
      ...init,
      body: json === undefined ? body : JSON.stringify(json),
      headers,
    }),
  );
  if (response.ok) return response;

  const errorBody = await withUnreachableError(() => readJson(response));
  if (response.status === 401 && signInId !== null) rejectSignIn(signInId);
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

/**
 * Send a request to a route that answers with a file, such as a photo, and return it. A failure
 * throws as `apiRequest()`'s does.
 */
export const apiRequestBlob = async (
  path: string,
  options: ApiRequestOptions = {},
): Promise<Blob> => {
  const response = await send(path, options);
  return withUnreachableError(() => response.blob());
};

type ApiEventOptions<T extends { type: string }, L extends T['type']> = ApiRequestOptions & {
  /**
   * The type of the stream's last event, which the request returns, or the types, for a stream
   * that ends with one of several.
   */
  last: L | readonly L[];
  /** Called with each event before the last, as it arrives. */
  onEvent: (event: Exclude<T, { type: L | 'error' }>) => void;
};

// The data of an event, from its `data:` lines, or null for an event without any, such as the
// server's keep-alive comment.
const eventData = (event: string): string | null => {
  const lines = event.split('\n').filter((line) => line.startsWith('data:'));
  return lines.length === 0 ? null : lines.map((line) => line.slice('data:'.length)).join('\n');
};

/**
 * Send a request to a route that answers with server-sent events, each with JSON data that has
 * its `type`, as the contract in `openapi.json` describes, and return the `last` event, the first
 * of the `last` types. An `error` event, which carries the API's error body, throws
 * `ApiRequestError`, as an error status does, and so does a stream that ends before its last
 * event.
 */
export const apiRequestEvents = async <T extends { type: string }, L extends T['type']>(
  path: string,
  { last, onEvent, ...options }: ApiEventOptions<T, L>,
): Promise<Extract<T, { type: L }>> => {
  const lastTypes: readonly string[] = typeof last === 'string' ? [last] : last;
  const response = await send(path, options);
  if (response.body === null) throw logged(new ApiRequestError(path, response, undefined));
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  try {
    let pending = '';
    while (true) {
      const { done, value } = await withUnreachableError(() => reader.read());
      if (done) break;
      // A blank line ends an event, and the text after the last one waits for the next read.
      const events = (pending + value).split('\n\n');
      pending = events.pop() ?? '';
      for (const text of events) {
        const data = eventData(text);
        if (data === null) continue;
        const event = parseJson(data) as T | undefined;
        if (event === undefined) throw logged(new ApiRequestError(path, response, undefined));
        if (event.type === 'error') throw logged(new ApiRequestError(path, response, event));
        if (lastTypes.includes(event.type)) return event as Extract<T, { type: L }>;
        onEvent(event as Exclude<T, { type: L | 'error' }>);
      }
    }
  } finally {
    // Drops what the server would still send. A stream that already failed rejects, and its
    // error is the one thrown.
    await reader.cancel().catch(() => undefined);
  }
  throw logged(new ApiRequestError(path, response, undefined));
};
