export function formatMoney(amountMinor: number, currency: string): string {
  const formatter = new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency,
  });
  const { maximumFractionDigits = 2 } = formatter.resolvedOptions();
  const scale = 10 ** maximumFractionDigits;
  // Whole amounts read as "₹11,500", not "₹11,500.00".
  if (amountMinor % scale === 0) {
    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency,
      minimumFractionDigits: 0,
      maximumFractionDigits: 0,
    }).format(amountMinor / scale);
  }
  return formatter.format(amountMinor / scale);
}

/** Rupees a person typed ("25,000") → paise. Whole rupees only, so no fraction reaches money. */
export function rupeesToMinor(text: string): number | null {
  const digits = text.replace(/[,\s₹]/g, "");
  if (!/^\d{1,9}$/.test(digits)) return null;
  const rupees = Number.parseInt(digits, 10);
  return rupees > 0 ? rupees * 100 : null;
}

/** Paise → whole rupees for an input box (limits are set in whole rupees). */
export function minorToWholeRupees(amountMinor: number): number {
  return (amountMinor - (amountMinor % 100)) / 100;
}
