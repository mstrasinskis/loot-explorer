import type React from 'react';
import { BooleanToggleField } from '../../components/fields/BooleanToggleField';

interface PresentToggleProps {
  value: boolean;
  onChange: (value: boolean) => void;
  testId: string;
  label?: string;
  disabled?: boolean;
  readOnly?: boolean;
}

const PresentToggle: React.FC<PresentToggleProps> = ({
  value,
  onChange,
  testId,
  label = 'Present',
  disabled,
  readOnly,
}) => {
  return (
    <div
      className={`w-fit rounded-full border px-3 py-1.5 ${
        value
          ? 'border-amber-300 bg-amber-100 text-amber-900 dark:border-amber-700 dark:bg-amber-950/70 dark:text-amber-100'
          : 'border-slate-200 bg-white text-slate-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300'
      }`}
    >
      <BooleanToggleField
        value={value}
        onChange={onChange}
        ariaLabel="Mark item as present"
        testId={testId}
        disabled={disabled}
        readOnly={readOnly}
        labelContent={
          <span className="text-[10px] font-bold uppercase tracking-[0.18em]">{label}</span>
        }
      />
    </div>
  );
};

export default PresentToggle;
