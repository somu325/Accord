import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import {
  Button,
  ErrorBanner,
  Field,
  inputClass,
  Screen,
  Segmented,
} from "../components/ui";
import { useAddClient } from "../features/org/api";

type Plan = "hvac" | "electrical";

const PLANS: { id: Plan; label: string; detail: string }[] = [
  {
    id: "hvac",
    label: "HVAC",
    detail:
      "Quarterly servicing of the covered units. Extra units and gas top-ups are billable; refrigerant swaps need an expert.",
  },
  {
    id: "electrical",
    label: "Electrical",
    detail:
      "Monthly inspection included. Socket installs are billable; panel upgrades need an expert; live-line work is not allowed.",
  },
];

/** A business you work for. It gets a service plan, which is what Accord checks changes against. */
export function NewClientScreen() {
  const navigate = useNavigate();
  const add = useAddClient();
  const [name, setName] = useState("");
  const [plan, setPlan] = useState<Plan>("hvac");
  const [units, setUnits] = useState("10");
  const unitCount = Number.parseInt(units, 10);
  const unitsOk =
    plan !== "hvac" ||
    (/^\d+$/.test(units) && unitCount >= 1 && unitCount <= 50);

  const submit = async (ev: FormEvent) => {
    ev.preventDefault();
    if (!name.trim() || !unitsOk) return;
    try {
      await add.mutateAsync({
        name: name.trim(),
        plan,
        covered_units: plan === "hvac" ? unitCount : 10,
      });
      navigate("/team?view=clients", { replace: true });
    } catch {
      // Shown by ErrorBanner.
    }
  };

  return (
    <Screen back="/team?view=clients" title="Add a client">
      <form onSubmit={(ev) => void submit(ev)} className="space-y-6">
        <ErrorBanner error={add.error} />
        <Field label="Client name" htmlFor="client-name">
          <input
            id="client-name"
            required
            autoFocus
            maxLength={80}
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Lakeview Mall"
            className={inputClass}
          />
        </Field>
        <div className="space-y-2">
          <p className="px-1 text-sm font-medium text-ink">Service plan</p>
          <Segmented
            label="Service plan"
            value={plan}
            options={PLANS.map((p) => ({ id: p.id, label: p.label }))}
            onChange={setPlan}
          />
          <p className="px-1 text-[14px] leading-snug text-ink-soft">
            {PLANS.find((p) => p.id === plan)?.detail}
          </p>
        </div>
        {plan === "hvac" && (
          <Field
            label="Units covered"
            htmlFor="client-units"
            hint="Named AC-01, AC-02 and so on. AC-07 runs on older R-22 gas."
          >
            <input
              id="client-units"
              inputMode="numeric"
              value={units}
              onChange={(e) => setUnits(e.target.value)}
              className={inputClass}
            />
          </Field>
        )}
        <Button
          type="submit"
          size="lg"
          className="w-full"
          disabled={add.isPending || !name.trim() || !unitsOk}
        >
          {add.isPending ? "Adding…" : "Add client"}
        </Button>
      </form>
    </Screen>
  );
}
