import React from 'react';
import LoadError from '../../components/app/LoadError';
import { TextListField } from '../../components/fields/TextListField';
import { Button } from '../../components/ui/button';
import { useAppDialog } from '../../hooks/useAppDialog';
import { MAX_PROFILE_NOTES, type Note } from '../../item/note';
import { applyNoteDrafts, buildNoteDrafts, newNoteDraft } from '../../item/noteDraft';
import { useProfile, useSaveProfile } from './profileApi';

type ProfileNotesFormProps = {
  notes: Note[];
};

const ProfileNotesForm: React.FC<ProfileNotesFormProps> = ({ notes }) => {
  const { dialogNode, showAlert } = useAppDialog();
  const { mutateAsync: saveProfile, isPending: isSaving } = useSaveProfile();
  // The form starts from the notes as loaded, and from the saved ones after each save. A refetch
  // in between leaves the inputs alone, so nothing typed is lost.
  const [initialDraft, setInitialDraft] = React.useState(() => buildNoteDrafts(notes));
  const [draft, setDraft] = React.useState(initialDraft);
  const hasChanges = JSON.stringify(draft) !== JSON.stringify(initialDraft);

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
    <form onSubmit={handleSubmit} className="space-y-4">
      <TextListField
        value={draft}
        onChange={setDraft}
        newRow={newNoteDraft}
        max={MAX_PROFILE_NOTES}
        rowLabel="Note"
        testIdPrefix="settings-profile-note"
        disabled={isSaving}
      />
      <Button
        type="submit"
        disabled={isSaving || !hasChanges}
        data-test-id="settings-profile-save-button"
      >
        Save
      </Button>
      {dialogNode}
    </form>
  );
};

const SettingsProfileSection: React.FC = () => {
  const { data: profile, error, isError, isFetching, refetch } = useProfile();

  return (
    <div data-test-id="settings-profile-section" className="space-y-4">
      <p className="theme-muted-text text-sm">
        Notes about you: what you do, your habits, your reasons to keep things. The review of your
        belongings reads them.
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
        <p className="text-sm text-slate-500 dark:text-slate-400">Loading...</p>
      )}
    </div>
  );
};

export default SettingsProfileSection;
