import type React from 'react';
import { ChevronLeft, ChevronRight, X } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Dialog, DialogClose, DialogContent, DialogTitle } from '../../components/ui/dialog';
import ItemDetail from './ItemDetail';

type ItemDialogProps = {
  itemId: string;
  /** The items to page through with the arrows, in order. Empty when the link carried none. */
  itemIds: string[];
  onClose: () => void;
  onOpen: (itemId: string) => void;
};

/** An item in a dialog over the page, with arrows through the items of the answer that cited it. */
const ItemDialog: React.FC<ItemDialogProps> = ({ itemId, itemIds, onClose, onOpen }) => {
  const index = itemIds.indexOf(itemId);
  const hasPages = index !== -1 && itemIds.length > 1;
  const previousId = index > 0 ? itemIds[index - 1] : undefined;
  const nextId = index !== -1 && index < itemIds.length - 1 ? itemIds[index + 1] : undefined;

  return (
    <Dialog
      open
      onOpenChange={(isOpen) => {
        if (!isOpen) onClose();
      }}
    >
      <DialogContent
        data-test-id="item-dialog"
        aria-describedby={undefined}
        showCloseButton={false}
        className="top-0 left-0 flex h-dvh w-screen max-w-none translate-x-0 translate-y-0 flex-col gap-0 overflow-hidden rounded-none p-0 sm:top-4 sm:left-1/2 sm:h-[calc(100dvh-2rem)] sm:w-[calc(100%-2rem)] sm:max-w-6xl sm:-translate-x-1/2 sm:rounded-4xl"
      >
        <DialogTitle className="sr-only">Item</DialogTitle>
        <div className="flex shrink-0 items-center justify-between gap-3 border-b border-border px-4 py-2 md:px-8">
          {hasPages ? (
            <div className="flex items-center gap-2">
              <Button
                type="button"
                variant="outline"
                size="icon"
                data-test-id="item-dialog-previous"
                aria-label="Previous item"
                disabled={previousId === undefined}
                onClick={() => {
                  if (previousId !== undefined) onOpen(previousId);
                }}
              >
                <ChevronLeft aria-hidden="true" />
              </Button>
              <span
                data-test-id="item-dialog-position"
                className="theme-subtle-text text-sm font-medium tabular-nums"
              >
                {index + 1} of {itemIds.length}
              </span>
              <Button
                type="button"
                variant="outline"
                size="icon"
                data-test-id="item-dialog-next"
                aria-label="Next item"
                disabled={nextId === undefined}
                onClick={() => {
                  if (nextId !== undefined) onOpen(nextId);
                }}
              >
                <ChevronRight aria-hidden="true" />
              </Button>
            </div>
          ) : (
            <span />
          )}
          <DialogClose asChild>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              data-test-id="item-dialog-close"
              aria-label="Close"
            >
              <X aria-hidden="true" />
            </Button>
          </DialogClose>
        </div>
        {/* Keyed by the item, so that the next item starts at the top. */}
        <div key={itemId} className="min-h-0 flex-1 overflow-y-auto text-base">
          <ItemDetail itemId={itemId} onDeleted={onClose} />
        </div>
      </DialogContent>
    </Dialog>
  );
};

export default ItemDialog;
