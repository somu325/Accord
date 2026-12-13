import { useState, type FormEvent } from "react";
import type { components } from "../../api/schema";
import {
  Button,
  cx,
  Field,
  inputClass,
  MoneyDisplay,
} from "../../components/ui";
import { CHANGE_TYPE_COPY } from "../../lib/labels";
import type { ChangeSlotsInput } from "./api";

type RateLine = components["schemas"]["RateLine"];
type Clause = components["schemas"]["Clause"];
type ChangeSlots = components["schemas"]["ChangeSlots"];
type Unit = components["schemas"]["Unit"];
type ChangeType = "addition" | "reduction" | "substitution" | "schedule";

interface Row {
  code: string;
  description: string;
  quantity: number;
  unit: Unit;
  assets: string;
}

const OTHER = "__other__";

function humanize(code: string): string {
  const text = code.replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** Services the agreement already includes, read from its "included" clauses. */
function includedServices(clauses: Clause[]): string[] {
  return clauses
    .filter((c) => c.kind === "included")
    .flatMap((c) => {
      const services = c.structured.included_services;
      return Array.isArray(services)
        ? services.filter((s): s is string => typeof s === "string")
        : [];
    });
}

function rowsFromSlots(
  slots: ChangeSlots | undefined,
  fallback: RateLine | undefined,
): Row[] {
  const items = slots?.items?.value;
  if (items && items.length > 0) {
    return items.map((it) => ({
      code: it.rate_code ?? OTHER,
      description: it.description,
      quantity: it.quantity.value,
      unit: it.quantity.unit,
      assets: it.asset_ids.join(", "),
    }));
  }
  return [
    {
      code: fallback?.code ?? OTHER,
      description: fallback?.description ?? "",
      quantity: 1,
      unit: fallback?.unit ?? "unit",
      assets: "",
    },
  ];
}

function slot<T>(value: T | null | undefined) {
  return value === null || value === undefined || value === ""
    ? { value: null, status: "unset" as const, source: "system" as const }
    : { value, status: "proposed" as const, source: "manual" as const };
}

export function ChangeComposer({
  rateLines,
  clauses,
  initial,
  mode,
  pending,
  onSubmit,
  onCancel,
}: {
  rateLines: RateLine[];
  clauses: Clause[];
  initial?: ChangeSlots;
  mode: "create" | "revise";
  pending: boolean;
  onSubmit: (slots: ChangeSlotsInput) => void;
  onCancel?: () => void;
}) {
  const included = includedServices(clauses);
  const [changeType, setChangeType] = useState<ChangeType>(
    (initial?.change_type?.value as ChangeType | null | undefined) ??
      "addition",
  );
  const [rows, setRows] = useState<Row[]>(() =>
    rowsFromSlots(initial, rateLines[0]),
  );
  const [date, setDate] = useState(initial?.requested_date?.value ?? "");
  const [swapFrom, setSwapFrom] = useState(
    initial?.substitution?.value?.from_item ?? "",
  );
  const [swapTo, setSwapTo] = useState(
    initial?.substitution?.value?.to_item ?? "",
  );
  const [notes, setNotes] = useState(initial?.notes?.value ?? "");

  const updateRow = (index: number, patch: Partial<Row>) =>
    setRows((prev) =>
      prev.map((r, i) => (i === index ? { ...r, ...patch } : r)),
    );

  const pickItem = (index: number, code: string) => {
    const line = rateLines.find((l) => l.code === code);
    if (line) {
      updateRow(index, {
        code,
        description: line.description,
        unit: line.unit,
      });
    } else if (code === OTHER) {
      updateRow(index, { code, description: "" });
    } else {
      updateRow(index, { code, description: humanize(code), unit: "visit" });
    }
  };

  const submit = (ev: FormEvent) => {
    ev.preventDefault();
    const items = rows
      .filter((r) => r.description.trim() || r.code !== OTHER)
      .map((r) => ({
        rate_code: r.code === OTHER ? null : r.code,
        description: r.description.trim() || humanize(r.code),
        quantity: { value: r.quantity, unit: r.unit },
        asset_ids: r.assets
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      }));
    const hasSwap = Boolean(swapFrom.trim() && swapTo.trim());
    onSubmit({
      change_type: { value: changeType, status: "proposed", source: "manual" },
      items: items.length > 0 ? slot(items) : slot(null),
      requested_date: slot(date.trim()),
      substitution: hasSwap
        ? slot({ from_item: swapFrom.trim(), to_item: swapTo.trim() })
        : slot(null),
      notes: slot(notes.trim()),
    });
  };

  return (
    <form onSubmit={submit} className="space-y-5" aria-label="Write the change">
      <fieldset>
        <legend className="mb-2 text-sm font-medium text-ink">
          What kind of change?
        </legend>
        <div className="flex flex-wrap gap-2">
          {(Object.keys(CHANGE_TYPE_COPY) as ChangeType[]).map((type) => (
            <label
              key={type}
              className={cx(
                "inline-flex min-h-11 cursor-pointer items-center rounded-full px-4 text-sm font-medium ring-1 ring-inset transition",
                changeType === type
                  ? "bg-ink text-white ring-ink"
                  : "bg-white text-ink-soft ring-line hover:text-ink",
              )}
            >
              <input
                type="radio"
                name="change-type"
                value={type}
                checked={changeType === type}
                onChange={() => setChangeType(type)}
                className="sr-only"
              />
              {CHANGE_TYPE_COPY[type]}
            </label>
          ))}
        </div>
      </fieldset>

      <div className="space-y-3">
        <p className="text-sm font-medium text-ink">What work?</p>
        {rows.map((row, index) => {
          const line = rateLines.find((l) => l.code === row.code);
          return (
            <div key={index} className="space-y-3 rounded-2xl bg-paper p-3.5">
              <div className="grid grid-cols-[1fr_5.5rem] gap-3">
                <Field label="Item" htmlFor={`item-${index}`}>
                  <select
                    id={`item-${index}`}
                    value={row.code}
                    onChange={(e) => pickItem(index, e.target.value)}
                    className={inputClass}
                  >
                    <optgroup label="Price list">
                      {rateLines.map((l) => (
                        <option key={l.code} value={l.code}>
                          {l.description}
                        </option>
                      ))}
                    </optgroup>
                    {included.length > 0 && (
                      <optgroup label="Already in the agreement">
                        {included.map((code) => (
                          <option key={code} value={code}>
                            {humanize(code)}
                          </option>
                        ))}
                      </optgroup>
                    )}
                    <option value={OTHER}>Something else…</option>
                  </select>
                </Field>
                <Field label="How many" htmlFor={`qty-${index}`}>
                  <input
                    id={`qty-${index}`}
                    type="number"
                    inputMode="numeric"
                    min={1}
                    value={row.quantity}
                    onChange={(e) =>
                      updateRow(index, {
                        quantity: Math.max(1, Number(e.target.value) || 1),
                      })
                    }
                    className={inputClass}
                  />
                </Field>
              </div>
              {row.code === OTHER && (
                <Field
                  label="Describe it"
                  htmlFor={`desc-${index}`}
                  hint="Not on the price list, so Accord will flag the price as unknown."
                >
                  <input
                    id={`desc-${index}`}
                    type="text"
                    value={row.description}
                    onChange={(e) =>
                      updateRow(index, { description: e.target.value })
                    }
                    className={inputClass}
                  />
                </Field>
              )}
              <Field
                label="Which units? (optional)"
                htmlFor={`assets-${index}`}
              >
                <input
                  id={`assets-${index}`}
                  type="text"
                  placeholder="e.g. AC-B1, AC-B2"
                  value={row.assets}
                  onChange={(e) => updateRow(index, { assets: e.target.value })}
                  className={inputClass}
                />
              </Field>
              <div className="flex items-center justify-between text-xs text-ink-soft">
                <span>
                  {line ? (
                    <>
                      List price{" "}
                      <MoneyDisplay
                        amountMinor={line.price.amount_minor}
                        currency={line.price.currency}
                        className="font-medium text-ink"
                      />{" "}
                      per {line.unit}
                    </>
                  ) : included.includes(row.code) ? (
                    "Included in the agreement"
                  ) : (
                    "Price unknown"
                  )}
                </span>
                {rows.length > 1 && (
                  <button
                    type="button"
                    onClick={() =>
                      setRows((prev) => prev.filter((_, i) => i !== index))
                    }
                    className="min-h-11 px-2 font-medium text-rose-700"
                  >
                    Remove
                  </button>
                )}
              </div>
            </div>
          );
        })}
        <Button
          variant="ghost"
          onClick={() =>
            setRows((prev) => [
              ...prev,
              {
                code: OTHER,
                description: "",
                quantity: 1,
                unit: "unit",
                assets: "",
              },
            ])
          }
        >
          + Add another item
        </Button>
      </div>

      <div className="grid gap-4">
        <Field
          label="Needed by"
          htmlFor="needed-by"
          hint="Leave empty if the date doesn't change."
        >
          <input
            id="needed-by"
            type="date"
            value={date}
            onChange={(e) => setDate(e.target.value)}
            className={inputClass}
          />
        </Field>
        <Field label="Note (optional)" htmlFor="change-notes">
          <input
            id="change-notes"
            type="text"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            className={inputClass}
          />
        </Field>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <Field label="Replace part" htmlFor="swap-from">
          <input
            id="swap-from"
            type="text"
            placeholder="e.g. R-22"
            value={swapFrom}
            onChange={(e) => setSwapFrom(e.target.value)}
            className={inputClass}
          />
        </Field>
        <Field label="With" htmlFor="swap-to">
          <input
            id="swap-to"
            type="text"
            placeholder="e.g. R-410A"
            value={swapTo}
            onChange={(e) => setSwapTo(e.target.value)}
            className={inputClass}
          />
        </Field>
      </div>

      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={pending}>
          {mode === "create" ? "Save change" : "Save correction"}
        </Button>
        {onCancel && (
          <Button variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </form>
  );
}
