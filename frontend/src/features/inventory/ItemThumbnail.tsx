import type React from 'react';
import { cn } from '../../lib/utils';

type ItemThumbnailProps = {
  /** The item's name: its initial stands in for a missing photo. */
  name: string;
  /** The item's thumbnail, a data URL, or none. */
  photo: string | null | undefined;
  /** The photo's alt: the name, or empty where the name stands beside it. */
  alt?: string;
  /** The size and the corners, such as `size-12 rounded-lg` in a row. */
  className: string;
};

/** An item's thumbnail, cropped to its box, or the name's initial on a muted fill. */
const ItemThumbnail: React.FC<ItemThumbnailProps> = ({ name, photo, alt = name, className }) =>
  photo ? (
    <img src={photo} alt={alt} className={cn('shrink-0 object-cover', className)} />
  ) : (
    <span
      {...(alt === '' ? { 'aria-hidden': true } : { role: 'img', 'aria-label': alt })}
      className={cn(
        'flex shrink-0 items-center justify-center bg-muted text-muted-foreground',
        className,
      )}
    >
      {name.charAt(0)}
    </span>
  );

export default ItemThumbnail;
