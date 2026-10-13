import type React from 'react';
import { useRef, useState } from 'react';
import { flushSync } from 'react-dom';
import { Check, Copy, Eye, EyeOff } from 'lucide-react';
import { FieldShell } from '../../components/fields/FieldShell';
import { getDescribedBy } from '../../components/fields/fieldShared';
import { Button } from '../../components/ui/button';
import { Input } from '../../components/ui/input';
import { cn } from '../../lib/utils';

type TokenFieldProps = {
  label: React.ReactNode;
  value: string;
  // Without it, the field is read-only and has a copy button.
  onChange?: (value: string) => void;
  // Password managers save and fill the token as the password of a hidden username field.
  autoComplete: 'new-password' | 'current-password' | 'off';
  name?: string;
  description?: React.ReactNode;
  errorMessage?: string;
  disabled?: boolean;
  testIdPrefix: string;
};

type CopyStatus = 'idle' | 'copied' | 'selected';

const COPY_STATUS_TEXT: Record<CopyStatus, string> = {
  idle: '',
  copied: 'Copied.',
  selected: 'Selected. Press Ctrl+C or ⌘C to copy it.',
};

const TokenField: React.FC<TokenFieldProps> = ({
  label,
  value,
  onChange,
  autoComplete,
  name,
  description,
  errorMessage,
  disabled,
  testIdPrefix,
}) => {
  const [isVisible, setIsVisible] = useState(false);
  const [copyStatus, setCopyStatus] = useState<CopyStatus>('idle');
  const inputRef = useRef<HTMLInputElement>(null);
  const invalid = Boolean(errorMessage);

  const copyToken = async () => {
    try {
      // Missing outside secure contexts, such as plain HTTP from `npm run dev-host`.
      if (!navigator.clipboard) throw new Error('The Clipboard API is unavailable.');
      await navigator.clipboard.writeText(value);
      setCopyStatus('copied');
    } catch {
      // Browsers do not copy from a password field, so the token is shown before it is selected.
      flushSync(() => setIsVisible(true));
      inputRef.current?.select();
      setCopyStatus('selected');
    }
  };

  return (
    <FieldShell
      label={label}
      description={description}
      invalid={invalid}
      errorMessage={errorMessage}
    >
      {({ id, descriptionId, errorId }) => (
        <>
          {/* The buttons sit over the field's end, so that its focus outline goes round them. */}
          <div className="relative">
            <Input
              ref={inputRef}
              id={id}
              name={name}
              type={isVisible ? 'text' : 'password'}
              value={value}
              readOnly={!onChange}
              onChange={onChange && ((event) => onChange(event.target.value))}
              autoComplete={autoComplete}
              autoCapitalize="off"
              autoCorrect="off"
              spellCheck={false}
              disabled={disabled}
              aria-invalid={invalid || undefined}
              aria-describedby={getDescribedBy(descriptionId, errorId)}
              className={cn('font-mono', onChange ? 'pr-12' : 'pr-24')}
              data-test-id={`${testIdPrefix}-input`}
            />
            <div className="absolute inset-y-0 right-0.5 flex items-center">
              <Button
                type="button"
                variant="ghost"
                size="icon"
                aria-label="Show token"
                aria-pressed={isVisible}
                onClick={() => setIsVisible((visible) => !visible)}
                data-test-id={`${testIdPrefix}-show-button`}
              >
                {isVisible ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}
              </Button>
              {!onChange && (
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label="Copy token"
                  onClick={() => void copyToken()}
                  data-test-id={`${testIdPrefix}-copy-button`}
                >
                  {copyStatus === 'copied' ? (
                    <Check aria-hidden="true" />
                  ) : (
                    <Copy aria-hidden="true" />
                  )}
                </Button>
              )}
            </div>
          </div>
          {!onChange && (
            <p
              role="status"
              className="text-sm text-muted-foreground"
              data-test-id={`${testIdPrefix}-copy-status`}
            >
              {COPY_STATUS_TEXT[copyStatus]}
            </p>
          )}
        </>
      )}
    </FieldShell>
  );
};

export default TokenField;
