import type React from 'react';
import { Van } from 'lucide-react';
import { AspectRatio } from '../../../components/ui/aspect-ratio';
import { DashboardValue, DashboardLabel } from './DashboardText';

type ItemVolumeCardProps = {
  totalLiters: number;
  vans: number;
};

const ItemVolumeCard: React.FC<ItemVolumeCardProps> = ({ totalLiters, vans }) => {
  const cubicMeters = totalLiters / 1000;

  return (
    <div className="w-full max-w-[200px]">
      <AspectRatio ratio={1}>
        <div className="flex h-full w-full flex-col items-center justify-center rounded-2xl border border-border bg-card p-4 shadow-sm">
          <div className="flex items-center gap-2">
            <DashboardValue>
              {vans.toLocaleString(undefined, { maximumFractionDigits: 2 })}
            </DashboardValue>
            <Van className="size-8 text-foreground" aria-hidden="true" />
          </div>
          <DashboardLabel className="mt-2 text-center">
            Approximate Volume (
            {cubicMeters.toLocaleString(undefined, { maximumFractionDigits: 1 })}m³)
          </DashboardLabel>
        </div>
      </AspectRatio>
    </div>
  );
};

export default ItemVolumeCard;
