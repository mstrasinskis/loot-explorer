import React from 'react';
import LoadError from '../../components/app/LoadError';
import { TextListField } from '../../components/fields/TextListField';
import { Button } from '../../components/ui/button';
import { useAppDialog } from '../../hooks/useAppDialog';
import { MAX_PROFILE_NOTES, type Note } from '../../item/note';
import {
  applyNoteDrafts,
  buildNoteDrafts,
  type NoteDraft,
  newNoteDraft,
} from '../../item/noteDraft';
import { useProfile, useSaveProfile } from './profileApi';

/** Where a note came from, while its text is the one that the decluttering agent saved. */
const noteOrigin = ({ text, original }: NoteDraft): string | null =>
  original?.source === 'decluttering' && text.trim() === original.text ? 'From decluttering' : null;

type ProfileNotesFormProps = {
  notes: Note[];
};

const ProfileNotesForm: React.FC<ProfileNotesFormProps> = ({ notes }) => {
  const { dialogNode, showAlert } = useAppDialog();
  const { mutateAsync: saveProfile, isPending: isSaving } = useSaveProfile();
  // The form starts from the notes as loaded, and from the saved ones after each save. A refetch
  // in between, such as an import's, shows its notes while nothing is changed, and otherwise
  // leaves the inputs alone, so nothing typed is lost.
  const [initialDraft, setInitialDraft] = React.useState(() => buildNoteDrafts(notes));
  const [draft, setDraft] = React.useState(initialDraft);
  const [shownNotes, setShownNotes] = React.useState(notes);
  const hasChanges = JSON.stringify(draft) !== JSON.stringify(initialDraft);
  if (notes !== shownNotes) {
    setShownNotes(notes);
    if (!hasChanges) {
      const loadedDraft = buildNoteDrafts(notes);
      setInitialDraft(loadedDraft);
      setDraft(loadedDraft);
    }
  }

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    try {
      const saved = await saveProfile(applyNoteDrafts(draft));
      const savedDraft = buildNoteDrafts(saved.notes);
      setInitialDraft(savedDraft);
      setDraft(savedDraft);
    } catch (error) {
      console.error('Save error:', error);
      void showAlert({
        title: 'Save failed',
        message: 'The notes could not be saved. Please try again.',
        variant: 'danger',
      });
    }
  };

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-4">
      <TextListField
        variant="rows"
        value={draft}
        onChange={setDraft}
        newRow={newNoteDraft}
        max={MAX_PROFILE_NOTES}
        rowLabel="Note"
        placeholder="A note about you"
        detail={noteOrigin}
        testIdPrefix="settings-profile-note"
        disabled={isSaving}
      />
      <Button
        type="submit"
        size="sm"
        disabled={isSaving || !hasChanges}
        data-test-id="settings-profile-save-button"
        className="self-start"
      >
        {isSaving ? 'Saving…' : 'Save'}
      </Button>
      {dialogNode}
    </form>
  );
};

const SettingsProfileSection: React.FC = () => {
  const { data: profile, error, isError, isFetching, refetch } = useProfile();

  return (
    <div data-test-id="settings-profile-section" className="flex flex-col gap-4">
      <p className="max-w-prose">
        What you do, your habits, your reasons to keep things. The assistant and decluttering read
        these notes, and decluttering saves what you tell it.
      </p>

      {profile ? (
        <ProfileNotesForm notes={profile.notes} />
      ) : isError && !isFetching ? (
        <LoadError
          error={error}
          message="Couldn't load the notes about you."
          onRetry={() => void refetch()}
          testId="settings-profile-error"
        />
      ) : (
        <div role="status" className="flex flex-col gap-3">
          <span className="sr-only">Loading…</span>
          <div className="h-6 w-3/4 animate-pulse rounded-full bg-muted" />
          <div className="h-6 w-2/3 animate-pulse rounded-full bg-muted" />
        </div>
      )}
    </div>
  );
};

export default SettingsProfileSection;
