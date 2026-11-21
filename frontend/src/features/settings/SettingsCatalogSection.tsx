import React from 'react';
import { Button } from '../../components/ui/button';
import { useAppDialog } from '../../hooks/useAppDialog';
import { useUserStore } from '../../store';
import { formatAiCost } from '../../utils/aiUtils';
import { things } from '../../utils/formatUtils';
import { type CatalogImport, useExportCatalog, useImportCatalog } from './catalogArchiveApi';

const notesAboutYou = (count: number): string =>
  `${count} ${count === 1 ? 'note' : 'notes'} about you`;

/** What an import added, in one line, with its cost when the person shows the costs. */
const resultLine = (added: CatalogImport, showCost: boolean): string => {
  if (added.items === 0 && added.personNotes === 0) return 'The file held nothing new to add.';
  const parts: string[] = [];
  if (added.items > 0) parts.push(things(added.items));
  if (added.personNotes > 0) parts.push(notesAboutYou(added.personNotes));
  let text = `Added ${parts.join(' and ')}`;
  if (showCost && added.usage) text = `${text} · ${formatAiCost(added.usage.costCents)}`;
  if (!added.embedded) {
    text = `${text}. Some of them couldn't be made searchable: the search finds each once you save it again.`;
  }
  return text;
};

/**
 * The export of the catalog, a ZIP file of the things and the notes about the person that the
 * browser saves, and its import, which adds the things of such a file as new ones, after a
 * confirmation. Each shows its running state on its button, the import its result under them, and
 * a failure an alert.
 */
const SettingsCatalogSection: React.FC = () => {
  const { dialogNode, showAlert, showConfirm } = useAppDialog();
  const showAiCosts = useUserStore((state) => state.showAiCosts);
  const { mutateAsync: exportCatalog, isPending: isExporting } = useExportCatalog();
  const { mutateAsync: importCatalog, isPending: isImporting } = useImportCatalog();
  const [added, setAdded] = React.useState<CatalogImport | null>(null);
  const fileInputRef = React.useRef<HTMLInputElement>(null);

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
    const confirmed = await showConfirm({
      title: 'Import this catalog?',
      message: `Every thing in ${file.name} is added to your catalog as a new thing, even one you have already. Making them searchable spends AI credits.`,
      confirmLabel: 'Import',
    });
    if (!confirmed) return;
    setAdded(null);
    try {
      setAdded(await importCatalog(file));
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
        imported twice adds them twice. The notes about you that this catalog lacks join yours. The
        app makes the new things searchable, which spends AI credits.
      </p>
      <Button
        type="button"
        variant="secondary"
        size="sm"
        className="self-start"
        disabled={isImporting}
        onClick={() => fileInputRef.current?.click()}
        data-test-id="settings-import-button"
      >
        {isImporting ? 'Importing…' : 'Import'}
      </Button>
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
