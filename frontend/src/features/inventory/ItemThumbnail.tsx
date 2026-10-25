import type React from 'react';
import { cn } from '../../lib/utils';

type ItemThumbnailProps = {
  /** The item's name: its initial stands in for a missing photo. */
  name: string;
  /** The item's thumbnail, a data URL, null or empty for none, or undefined while it loads. */
  photo: string | null | undefined;
  /** The photo's alt: the name, or empty where the name stands beside it. */
  alt?: string;
  /** The size and the corners, such as `size-12 rounded-lg` in a row. */
  className: string;
  /** For the element itself, such as the ref of `useInView()`. */
  ref?: (element: HTMLElement | null) => void;
};

/**
 * An item's thumbnail, cropped to its box, or the name's initial on a muted fill, or the fill
 * alone while the thumbnail loads.
 */
const ItemThumbnail: React.FC<ItemThumbnailProps> = ({
  name,
  photo,
  alt = name,
  className,
  ref,
}) =>
  photo ? (
    <img ref={ref} src={photo} alt={alt} className={cn('shrink-0 object-cover', className)} />
  ) : (
    <span
      ref={ref}
      {...(alt === '' ? { 'aria-hidden': true } : { role: 'img', 'aria-label': alt })}
      className={cn(
        'flex shrink-0 items-center justify-center bg-muted text-muted-foreground',
        className,
      )}
    >
      {photo === undefined ? null : name.charAt(0)}
    </span>
  );

export default ItemThumbnail;
