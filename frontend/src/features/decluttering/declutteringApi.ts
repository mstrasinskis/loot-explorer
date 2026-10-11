import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiRequest } from '../../api/client';
import { ApiRequestError, type ErrorCode, userMessage } from '../../api/errors';
import type { components } from '../../api/schema.gen';

export type DeclutteringAnalysis = components['schemas']['DeclutteringAnalysis'];
type DeclutteringAnalysisResult = components['schemas']['DeclutteringAnalysisResult'];
export type DeclutteringGroup = components['schemas']['DeclutteringGroup'];

const ANALYSIS_QUERY_KEY = ['decluttering', 'analysis'] as const;

// Longer than the backend's 120 s deadline for the discovery, so the backend's 504 arrives first.
const ANALYSIS_TIMEOUT_MS = 130_000;

const UNAVAILABLE_MESSAGE = 'Decluttering is unavailable right now. Try again later.';

// The codes with a text of their own. The others get UNAVAILABLE_MESSAGE.
const ERROR_MESSAGES: Partial<Record<ErrorCode, string>> = {
  invalid_model_output: 'The analysis could not work out the groups. Try again.',
  sensitive_content: 'The analysis could not work out the groups. Try again.',
  provider_timeout: 'The analysis took too long. Try again.',
};

/** The account's latest analysis, or null while it has run none. */
const getAnalysis = async (): Promise<DeclutteringAnalysis | null> => {
  try {
    return await apiRequest<DeclutteringAnalysis>('/api/decluttering/analysis');
  } catch (error) {
    if (error instanceof ApiRequestError && error.code === 'not_found') return null;
    throw error;
  }
};

export const useAnalysis = () => useQuery({ queryKey: ANALYSIS_QUERY_KEY, queryFn: getAnalysis });

/**
 * Run the discovery over `itemIds`, the items the assistant named, or over the whole catalog with
 * null. A failure throws an Error whose message is for the user.
 */
const runAnalysis = async (itemIds: string[] | null): Promise<DeclutteringAnalysisResult> => {
  try {
    return await apiRequest<DeclutteringAnalysisResult>('/api/decluttering/analysis', {
      method: 'POST',
      json: itemIds === null ? undefined : { itemIds },
      signal: AbortSignal.timeout(ANALYSIS_TIMEOUT_MS),
    });
  } catch (error) {
    throw new Error(userMessage(error, UNAVAILABLE_MESSAGE, ERROR_MESSAGES));
  }
};

export const useRunAnalysis = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: runAnalysis,
    // A failed run shows its message at once, and the user decides.
    retry: false,
    onSuccess: ({ usage: _usage, ...analysis }) => {
      queryClient.setQueryData<DeclutteringAnalysis | null>(ANALYSIS_QUERY_KEY, analysis);
    },
  });
};
