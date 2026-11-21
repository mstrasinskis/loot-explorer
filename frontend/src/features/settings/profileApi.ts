import { type QueryClient, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiRequest } from '../../api/client';
import type { components } from '../../api/schema.gen';
import type { Note } from '../../item/note';

export type Profile = components['schemas']['Profile'];
type ProfileInput = components['schemas']['ProfileInput'];

const PROFILE_QUERY_KEY = ['profile'] as const;

/**
 * Read the profile again, after a write outside its form, such as a decluttering session's note or
 * an import's notes.
 */
export const invalidateProfile = (queryClient: QueryClient) =>
  queryClient.invalidateQueries({ queryKey: PROFILE_QUERY_KEY });

/** The notes about the person, as the server stores them. */
export const useProfile = () =>
  useQuery({ queryKey: PROFILE_QUERY_KEY, queryFn: () => apiRequest<Profile>('/api/profile') });

/**
 * Replace the notes about the person. The API rejects unknown fields, so the input names each
 * field it sends: a stored note carries the time it was first saved too, which an input leaves out.
 */
const saveProfile = (notes: Note[]): Promise<Profile> => {
  const input: ProfileInput = {
    notes: notes.map(({ text, source, relatedItemId }) => ({ text, source, relatedItemId })),
  };
  return apiRequest<Profile>('/api/profile', { method: 'PUT', json: input });
};

export const useSaveProfile = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: saveProfile,
    onSuccess: (profile) => queryClient.setQueryData(PROFILE_QUERY_KEY, profile),
  });
};
