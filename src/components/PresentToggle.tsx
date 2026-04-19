import React from 'react'

interface PresentToggleProps {
  checked: boolean
  onChange: (checked: boolean) => void
  testId: string
  label?: string
}

const PresentToggle: React.FC<PresentToggleProps> = ({
  checked,
  onChange,
  testId,
  label = 'Present',
}) => {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label="Mark item as present"
      data-test-id={testId}
      onClick={() => onChange(!checked)}
      className={`inline-flex items-center gap-2 rounded-full border px-2.5 py-1 text-[10px] font-black uppercase tracking-[0.18em] transition-all active:scale-95 ${
        checked
          ? 'border-amber-300 bg-amber-100 text-amber-900 dark:border-amber-700 dark:bg-amber-950/70 dark:text-amber-100'
          : 'border-slate-200 bg-white text-slate-500 hover:border-slate-300 hover:text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-400 dark:hover:border-slate-600 dark:hover:text-slate-200'
      }`}
    >
      <span>{label}</span>
      <span
        className={`relative h-4 w-7 shrink-0 rounded-full transition-colors ${
          checked ? 'bg-amber-500 dark:bg-amber-400' : 'bg-slate-300 dark:bg-slate-700'
        }`}
      >
        <span
          className={`absolute left-0.5 top-0.5 h-3 w-3 rounded-full bg-white shadow-sm transition-transform ${
            checked ? 'translate-x-3' : 'translate-x-0'
          }`}
        />
      </span>
    </button>
  )
}

export default PresentToggle
