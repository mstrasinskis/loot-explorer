import type { ItemSize } from '../itemSize';

const SIZE_VOLUME_LITERS: Record<ItemSize, number> = {
  XS: 0.2,
  S: 1,
  M: 25,
  L: 100,
  XL: 250,
};

export const getItemVolumeLiters = (size: ItemSize): number => SIZE_VOLUME_LITERS[size];

const VAN_LITERS = 12_000;

export const litersToVans = (liters: number): number => liters / VAN_LITERS;
