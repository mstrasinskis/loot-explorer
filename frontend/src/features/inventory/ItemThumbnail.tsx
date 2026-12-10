import type React from 'react';
import { useState } from 'react';
import { cn } from '../../lib/utils';

type ItemThumbnailProps = {
  /** The item's name: its initial stands in for a missing photo. */
  name: string;
  /**
   * The item's thumbnail, a data URL or its address, null or empty for none, or undefined while
   * the item loads.
   */
  photo: string | null | undefined;
  /** The photo's alt: the name, or empty where the name stands beside it. */
  alt?: string;
  /** The size and the corners, such as `size-12 rounded-lg` in a row. */
  className: string;
};

/**
 * An item's thumbnail, cropped to its box on a muted fill while it loads, which the browser
 * loads once it comes near the window. The name's initial stands in for a missing photo or one
 * that fails to load, and the fill alone while the item loads.
 */
const ItemThumbnail: React.FC<ItemThumbnailProps> = ({ name, photo, alt = name, className }) => {
  const [failed, setFailed] = useState<string | null>(null);

  return photo && photo !== failed ? (
    <img
      src={photo}
      alt={alt}
      loading="lazy"
      decoding="async"
      onError={() => setFailed(photo)}
      className={cn('shrink-0 bg-muted object-cover', className)}
    />
  ) : (
    <span
      {...(alt === '' ? { 'aria-hidden': true } : { role: 'img', 'aria-label': alt })}
      className={cn(
        'flex shrink-0 items-center justify-center bg-muted text-muted-foreground',
        className,
      )}
    >
      {photo === undefined ? null : name.charAt(0)}
    </span>
  );
};

export default ItemThumbnail;
