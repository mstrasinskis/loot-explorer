import type React from 'react';
import { useInView } from '../../hooks/useInView';
import { useItemThumbnail } from '../../item/itemQueries';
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
 * A stored item's thumbnail, loaded once it comes near the window, from the device or the API. A
 * thumbnail that fails to load shows the name's initial, as a missing photo does.
 */
const StoredItemThumbnail: React.FC<StoredItemThumbnailProps> = ({
  itemId,
  name,
  photoVersion,
  alt,
  className,
}) => {
  const [ref, inView] = useInView<HTMLElement>();
  const thumbnail = useItemThumbnail(itemId, photoVersion ?? null, inView && !!photoVersion);
  const photo = photoVersion === null || thumbnail.isError ? null : thumbnail.data;
  return <ItemThumbnail ref={ref} name={name} photo={photo} alt={alt} className={className} />;
};

export default StoredItemThumbnail;
