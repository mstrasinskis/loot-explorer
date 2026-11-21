import type { components } from './schema.gen';

export type ErrorCode = components['schemas']['ErrorDetail']['code'];
/** A kind of personal data that the privacy check of a photo finds. */
export type PrivacyCategory = NonNullable<
  components['schemas']['ErrorDetail']['categories']
>[number];
type ErrorResponse = components['schemas']['ErrorResponse'];

const SERVER_UNREACHABLE_MESSAGE =
  "Can't reach the Loot Explorer server. Check your connection and try again.";
// Every feature that calls a model can meet the limit, so the text is shared.
const RATE_LIMITED_MESSAGE = 'Too many AI requests in a minute. Wait a moment and try again.';

// Keyed by the generated union, so a new backend code fails `tsc` until it is listed here, and
// the features decide whether it needs a text of its own.
const ERROR_CODES: Record<ErrorCode, true> = {
  invalid_request: true,
  unauthorized: true,
  forbidden: true,
  invalid_signup_password: true,
  signup_closed: true,
  invalid_password: true,
  not_found: true,
  name_taken: true,
  unsupported_image: true,
  image_too_large: true,
  unsupported_audio: true,
  audio_too_large: true,
  request_too_large: true,
  not_an_archive: true,
  missing_catalog: true,
  invalid_catalog: true,
  unsupported_catalog_version: true,
  archive_too_large: true,
  too_many_notes: true,
  sensitive_content: true,
  personal_data: true,
  low_confidence: true,
  unsupported_content: true,
  invalid_model_output: true,
  call_limit_exceeded: true,
  rate_limited: true,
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
  /** What the privacy check found on a photo, with `personal_data`. Empty otherwise. */
  readonly categories: PrivacyCategory[];
  readonly requestId: string | null;

  constructor(path: string, response: Response, body: unknown) {
    const error = isErrorResponse(body) ? body : null;
    super(`${path} answered ${response.status} ${error?.error.code ?? 'without an API error'}`);
    this.name = 'ApiRequestError';
    this.status = response.status;
    this.code = error?.error.code ?? null;
    this.apiMessage = error?.error.message ?? null;
    this.categories = error?.error.categories ?? [];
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

/**
 * The text to show the user for a failed request. `messages` holds the feature's own texts for
 * some codes, and `fallback` covers the other codes and a response without an API error, except
 * `rate_limited`, whose text is the app's. No response at all gets the server message. Pure, so a
 * component may call it while rendering.
 */
export const userMessage = (
  error: unknown,
  fallback: string,
  messages: Partial<Record<ErrorCode, string>> = {},
): string => {
  if (error instanceof ApiRequestError) {
    const shared = error.code === 'rate_limited' ? RATE_LIMITED_MESSAGE : undefined;
    return (error.code === null ? undefined : messages[error.code]) ?? shared ?? fallback;
  }
  return error instanceof ServerUnreachableError ? SERVER_UNREACHABLE_MESSAGE : fallback;
};
