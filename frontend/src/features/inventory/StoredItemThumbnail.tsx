import type React from 'react';
import { itemPictureUrl } from '../../item/itemApi';
import ItemThumbnail from './ItemThumbnail';

type StoredItemThumbnailProps = {
  itemId: string;
  name: string;
  /** The item's `photoVersion`, null for no photo, or undefined while the item loads. */
  photoVersion: string | null | undefined;
  alt?: string;
  className: string;
};

/**
 * A stored item's thumbnail, from its address of this photo version. A thumbnail that fails to
 * load shows the name's initial, as a missing photo does.
 */
const StoredItemThumbnail: React.FC<StoredItemThumbnailProps> = ({
  itemId,
  name,
  photoVersion,
  alt,
  className,
}) => (
  <ItemThumbnail
    name={name}
    photo={photoVersion ? itemPictureUrl('thumbnail', itemId, photoVersion) : photoVersion}
    alt={alt}
    className={className}
  />
);

export default StoredItemThumbnail;
