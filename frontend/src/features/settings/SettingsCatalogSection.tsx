import React from 'react';
import { Button } from '../../components/ui/button';
import { useAppDialog } from '../../hooks/useAppDialog';
import { useUserStore } from '../../store';
import { formatAiCost } from '../../utils/aiUtils';
import { things } from '../../utils/formatUtils';
import { useAccount } from '../auth/accountApi';
import {
  type CatalogImport,
  type CatalogImportRequest,
  useExportCatalog,
  useImportCatalog,
} from './catalogArchiveApi';

const notesAboutYou = (count: number): string =>
  `${count} ${count === 1 ? 'note' : 'notes'} about you`;

type ImportResult = CatalogImport & { replaced: boolean };

/** What an import added, in one line, with its cost when the person shows the costs. */
const resultLine = (added: ImportResult, showCost: boolean): string => {
  if (added.items === 0 && added.personNotes === 0) {
    return added.replaced
      ? 'Replaced your catalog with an empty one.'
      : 'The file held nothing new to add.';
  }
  const parts: string[] = [];
  if (added.items > 0) parts.push(things(added.items));
  if (added.personNotes > 0) parts.push(notesAboutYou(added.personNotes));
  let text = `${added.replaced ? 'Replaced your catalog with' : 'Added'} ${parts.join(' and ')}`;
  if (showCost && added.usage) text = `${text} · ${formatAiCost(added.usage.costCents)}`;
  if (!added.embedded) {
    text = `${text}. Some of them couldn't be made searchable: the search finds each once you save it again.`;
  }
  return text;
};

/**
 * The export of the catalog, a ZIP file of the things and the notes about the person that the
 * browser saves, and its import, after a confirmation: *Import* adds the things of such a file as
 * new ones, and *Replace catalog* puts them and the file's notes about the person in place of the
 * catalog's, a restore without duplicates. Each shows its running state on its button, the import
 * its result under them, and a failure an alert.
 */
const SettingsCatalogSection: React.FC = () => {
  const { dialogNode, showAlert, showConfirm } = useAppDialog();
  const showAiCosts = useUserStore((state) => state.showAiCosts);
  const { data: account } = useAccount();
  const { mutateAsync: exportCatalog, isPending: isExporting } = useExportCatalog();
  const {
    mutateAsync: importCatalog,
    isPending: isImporting,
    variables: importing,
  } = useImportCatalog();
  const [added, setAdded] = React.useState<ImportResult | null>(null);
  const fileInputRef = React.useRef<HTMLInputElement>(null);
  // Which button opened the file chooser
  const replaceRef = React.useRef(false);

  const handleExport = async () => {
    try {
      await exportCatalog();
    } catch (error) {
      void showAlert({
        title: 'Export failed',
        message: error instanceof Error ? error.message : 'The catalog could not be exported.',
        variant: 'danger',
      });
    }
  };

  const handleFile = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    // The same file chosen again is a new choice.
    event.target.value = '';
    if (!file) return;
    const replace = replaceRef.current;
    const yours = account?.itemCount ? `Your ${things(account.itemCount)}` : 'Your things';
    const confirmed = await showConfirm(
      replace
        ? {
            title: 'Replace your catalog?',
            message: `${yours} and the notes about you are deleted, and the things and notes in ${file.name} take their place. Your chat and Before you buy stay. This can't be undone. Making the things searchable spends AI credits.`,
            confirmLabel: 'Replace',
            variant: 'danger',
          }
        : {
            title: 'Import this catalog?',
            message: `Every thing in ${file.name} is added to your catalog as a new thing, even one you have already. Making them searchable spends AI credits.`,
            confirmLabel: 'Import',
          },
    );
    if (!confirmed) return;
    setAdded(null);
    const request: CatalogImportRequest = { file, replace };
    try {
      setAdded({ ...(await importCatalog(request)), replaced: replace });
    } catch (error) {
      void showAlert({
        title: 'Import failed',
        message: error instanceof Error ? error.message : 'The file could not be imported.',
        variant: 'danger',
      });
    }
  };

  return (
    <div data-test-id="settings-catalog-section" className="flex flex-col gap-4">
      <p className="text-sm text-muted-foreground">
        Export your things, with their notes, functions and photos, and the notes about you, as a
        ZIP file. The file is not encrypted: anyone who has it can read your catalog, so keep it as
        safe as you would the catalog itself.
      </p>
      <Button
        type="button"
        variant="secondary"
        size="sm"
        className="self-start"
        disabled={isExporting}
        onClick={handleExport}
        data-test-id="settings-export-button"
      >
        {isExporting ? 'Exporting…' : 'Export catalog'}
      </Button>
      <p className="text-sm text-muted-foreground">
        Import adds the things of such a file to this catalog, each as a new thing, so a file
        imported twice adds them twice. The notes about you that this catalog lacks join yours.
        Replace catalog restores a catalog from such a file instead: your things and the notes about
        you are deleted, and the file's take their place. Either way, the app makes the new things
        searchable, which spends AI credits.
      </p>
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant="secondary"
          size="sm"
          disabled={isImporting}
          onClick={() => {
            replaceRef.current = false;
            fileInputRef.current?.click();
          }}
          data-test-id="settings-import-button"
        >
          {isImporting && !importing?.replace ? 'Importing…' : 'Import'}
        </Button>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          disabled={isImporting}
          onClick={() => {
            replaceRef.current = true;
            fileInputRef.current?.click();
          }}
          data-test-id="settings-replace-button"
        >
          {isImporting && importing?.replace ? 'Replacing…' : 'Replace catalog'}
        </Button>
      </div>
      <input
        ref={fileInputRef}
        type="file"
        accept=".zip,application/zip"
        className="hidden"
        onChange={handleFile}
        data-test-id="settings-import-input"
      />
      {added && (
        <p
          role="status"
          data-test-id="settings-catalog-status"
          className="text-sm text-muted-foreground"
        >
          {resultLine(added, showAiCosts)}
        </p>
      )}
      {dialogNode}
    </div>
  );
};

export default SettingsCatalogSection;
