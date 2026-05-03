import type React from "react";
import { PauseIcon } from "@heroicons/react/24/solid";
import type { Item } from "../../db";
import { isUsagePaused } from "../../usageHistory";
import { Avatar, AvatarBadge, AvatarFallback, AvatarImage } from "../ui/avatar";
import PresentBadge from "./PresentBadge";
import ContainerBadge from "./ContainerBadge";

type ItemAvatarProps = {
  item: Item;
  photo?: string;
  size?: "sm" | "default" | "lg" | "xl";
};

const ItemAvatar: React.FC<ItemAvatarProps> = ({ item, photo, size = "lg" }) => {
  const isPaused = isUsagePaused(item.usageHistory);
  const hasBadge = isPaused || item.isPresent || item.isContainer;

  return (
    <Avatar size={size}>
      <AvatarImage src={photo} alt={item.name} />
      <AvatarFallback>{item.name}</AvatarFallback>
      {hasBadge && (
        <AvatarBadge>
          {isPaused && <PauseIcon aria-hidden="true" />}
          {item.isPresent && <PresentBadge testId={`item-present-badge-${item.id}`} />}
          {item.isContainer && <ContainerBadge testId={`item-container-badge-${item.id}`} />}
        </AvatarBadge>
      )}
    </Avatar>
  );
};

export default ItemAvatar;
