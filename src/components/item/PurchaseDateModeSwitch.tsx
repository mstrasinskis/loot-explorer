import React from 'react'
import type { PurchaseDateInput } from '../../itemPurchaseDate'
import { TwoValueToggle } from '../fields/TwoValueToggle'

type PurchaseDateModeSwitchProps = {
  value: PurchaseDateInput
  onChange: (value: PurchaseDateInput) => void
  testIdPrefix: string
}

const PurchaseDateModeSwitch: React.FC<PurchaseDateModeSwitchProps> = ({
  value,
  onChange,
  testIdPrefix,
}) => (
  <TwoValueToggle
    value={value}
    onChange={onChange}
    ariaLabel="Purchase date input mode"
    options={[
      { value: 'owned-for', label: 'Owned For', testId: `${testIdPrefix}-mode-owned-for` },
      { value: 'date', label: 'Purchase Date', testId: `${testIdPrefix}-mode-date` },
    ]}
  />
)

export default PurchaseDateModeSwitch
