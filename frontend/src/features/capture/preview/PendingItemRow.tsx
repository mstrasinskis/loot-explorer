import React from 'react';
import { ImageIcon, Pencil } from 'lucide-react';
import { getDaysBetweenUsesLabel } from '../../../item/daysBetweenUses';
import { noteKey } from '../../../item/note';
import { cn } from '../../../lib/utils';
import { useUserStore } from '../../../store';
import { MoneyAmount } from '../../../components/MoneyAmount';
import ItemEditDialog from '../../inventory/ItemEditDialog';
import PhotoEditDialog from '../../inventory/PhotoEditDialog';
import type { PendingItem } from './types';
import { Button } from '../../../components/ui/button';
import { Switch } from '../../../components/ui/switch';

type PendingItemRowProps = {
  item: PendingItem;
  index: number;
  onToggleIgnore: (id: string) => void;
  onUpdateItem: (id: string, updates: Partial<PendingItem>) => void;
};

/**
 * A recognized item as a row of the review: its photo, which opens the photo's editor, its name and
 * notes, its editor and its keep switch, and under them its price and use. A skipped item keeps only
 * its name and its switch.
 */
const PendingItemRow: React.FC<PendingItemRowProps> = ({
  item,
  index,
  onToggleIgnore,
  onUpdateItem,
}) => {
  const [isEditorOpen, setIsEditorOpen] = React.useState(false);
  const [isPhotoModalOpen, setIsPhotoModalOpen] = React.useState(false);
  const rate = useUserStore((s) => s.moneyConversionRate);

  const hasPhoto = item.croppedPhoto.trim() !== '';

  return (
    <li id={`capture-card-${item.id}`} className="flex flex-col gap-3 py-4">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={() => setIsPhotoModalOpen(true)}
          aria-label={hasPhoto ? `Edit photo for ${item.name}` : 'Add photo'}
          className={cn(
            'group shrink-0 overflow-hidden rounded-2xl transition-opacity duration-150',
            item.ignored && 'opacity-50',
          )}
        >
          {hasPhoto ? (
            <img
              src={item.croppedPhoto}
              alt=""
              className="size-16 object-cover transition duration-150 group-hover:brightness-95"
            />
          ) : (
            <span className="flex size-16 items-center justify-center bg-muted text-muted-foreground transition-colors duration-150 group-hover:bg-accent">
              <ImageIcon aria-hidden="true" />
            </span>
          )}
        </button>
        <div className="min-w-0 flex-1">
          <h3 className={cn('wrap-anywhere', item.ignored && 'text-muted-foreground')}>
            {item.name}
          </h3>
          {item.notes.length > 0 && (
            <ul
              data-test-id={`capture-item-notes-${index + 1}`}
              className="line-clamp-2 text-sm text-muted-foreground"
            >
              {item.notes.map((note, noteIndex) => (
                <React.Fragment key={noteKey(note)}>
                  {noteIndex > 0 && ' '}
                  <li className="inline">{note.text}</li>
                </React.Fragment>
              ))}
            </ul>
          )}
        </div>
        {!item.ignored && (
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label={`Edit ${item.name}`}
            data-test-id={`capture-item-edit-button-${index + 1}`}
            onClick={() => setIsEditorOpen(true)}
          >
            <Pencil aria-hidden="true" />
          </Button>
        )}
        <Switch
          checked={!item.ignored}
          onCheckedChange={() => onToggleIgnore(item.id)}
          aria-label={`Keep ${item.name}`}
          data-test-id={`capture-item-ignore-toggle-${index + 1}`}
          className="mx-1"
        />
      </div>
      {!item.ignored && (
        <dl className="grid grid-cols-2 gap-x-6 text-sm lg:max-w-md lg:pl-19">
          <div className="flex justify-between gap-2">
            <dt className="text-muted-foreground">Price</dt>
            <dd className="font-medium tabular-nums">
              <MoneyAmount usd={item.purchasePrice} rate={rate} />
            </dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="text-muted-foreground">Use</dt>
            <dd className="text-right font-medium">
              {getDaysBetweenUsesLabel(item.daysBetweenUses)}
            </dd>
          </div>
        </dl>
      )}

      <PhotoEditDialog
        open={isPhotoModalOpen}
        onClose={() => setIsPhotoModalOpen(false)}
        photo={item.croppedPhoto}
        itemName={item.name}
        onSave={async (photo) => {
          onUpdateItem(item.id, { croppedPhoto: photo });
        }}
      />
      <ItemEditDialog
        open={isEditorOpen}
        onClose={() => setIsEditorOpen(false)}
        item={item}
        onSave={async (fields) => {
          onUpdateItem(item.id, fields);
        }}
      />
    </li>
  );
};

export default PendingItemRow;
