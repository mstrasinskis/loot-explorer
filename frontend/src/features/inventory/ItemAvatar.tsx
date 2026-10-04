import type React from 'react';
import type { Item } from '../../item/itemTypes';
import { Avatar, AvatarFallback, AvatarImage } from '../../components/ui/avatar';

type ItemAvatarProps = {
  item: Item;
  photo?: string;
  size?: 'sm' | 'default' | 'lg' | 'xl';
};

const ItemAvatar: React.FC<ItemAvatarProps> = ({ item, photo, size = 'lg' }) => (
  <Avatar size={size}>
    <AvatarImage src={photo} alt={item.name} />
    <AvatarFallback>{item.name.charAt(0)}</AvatarFallback>
  </Avatar>
);

export default ItemAvatar;
