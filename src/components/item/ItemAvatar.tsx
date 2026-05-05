import type React from "react";
import type { Item } from "../../db";
import { Avatar, AvatarBadge, AvatarFallback, AvatarImage } from "../ui/avatar";
import PresentBadge from "./PresentBadge";
import ContainerBadge from "./ContainerBadge";

type ItemAvatarProps = {
  item: Item;
  photo?: string;
  size?: "sm" | "default" | "lg" | "xl";
};

const ItemAvatar: React.FC<ItemAvatarProps> = ({ item, photo, size = "lg" }) => {
  const hasBadge = item.isPresent || item.isContainer;

  return (
    <Avatar size={size}>
      <AvatarImage src={photo} alt={item.name} />
      <AvatarFallback>{item.name}</AvatarFallback>
      {hasBadge && (
        <AvatarBadge>
          {item.isPresent && <PresentBadge testId={`item-present-badge-${item.id}`} />}
          {item.isContainer && <ContainerBadge testId={`item-container-badge-${item.id}`} />}
        </AvatarBadge>
      )}
    </Avatar>
  );
};

export default ItemAvatar;
