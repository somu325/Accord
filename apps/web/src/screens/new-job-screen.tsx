import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import {
  Button,
  ErrorBanner,
  Field,
  inputClass,
  Loading,
  Notice,
  Screen,
} from "../components/ui";
import {
  useAddJob,
  useClients,
  useOrgSummary,
  usePeople,
} from "../features/org/api";

/** Book a visit: which client, which technician, which day. It lands on the technician's Home. */
export function NewJobScreen() {
  const navigate = useNavigate();
  const summary = useOrgSummary();
  const clients = useClients();
  const people = usePeople();
  const add = useAddJob();
  const today = summary.data?.today ?? "";
  const technicians = (people.data?.people ?? []).filter(
    (p) => p.active && p.roles.includes("worker"),
  );
  const clientList = clients.data?.clients ?? [];

  const [chosenClient, setClientId] = useState("");
  const [chosenTechnician, setTechnicianId] = useState("");
  // When there is only one to choose, it is already chosen.
  const clientId =
    chosenClient ||
    (clientList.length === 1 ? (clientList[0]?.client.customer_id ?? "") : "");
  const technicianId =
    chosenTechnician ||
    (technicians.length === 1 ? (technicians[0]?.user_id ?? "") : "");
  const [date, setDate] = useState("");
  const [notes, setNotes] = useState("");
  const visitDate = date || today;
  const ready = clientId && technicianId && visitDate;

  const submit = async (ev: FormEvent) => {
    ev.preventDefault();
    if (!ready) return;
    try {
      await add.mutateAsync({
        client_id: clientId,
        technician_id: technicianId,
        visit_date: visitDate,
        notes: notes.trim() || null,
      });
      navigate("/team?view=jobs", { replace: true });
    } catch {
      // Shown by ErrorBanner.
    }
  };

  const loading = clients.isPending || people.isPending || summary.isPending;

  return (
    <Screen back="/team?view=jobs" title="Book a job">
      {loading && <Loading label="Loading…" />}
      {!loading && (clientList.length === 0 || technicians.length === 0) && (
        <Notice tone="waiting" title="First add a client and a technician">
          <p>
            A job is a visit by one of your technicians to one of your clients.{" "}
            <Link to="/team?view=clients" className="underline">
              Clients
            </Link>{" "}
            ·{" "}
            <Link to="/team?view=people" className="underline">
              People
            </Link>
          </p>
        </Notice>
      )}
      <form onSubmit={(ev) => void submit(ev)} className="space-y-5">
        <ErrorBanner error={add.error} />
        <Field label="Client" htmlFor="job-client">
          <select
            id="job-client"
            value={clientId}
            onChange={(e) => setClientId(e.target.value)}
            className={inputClass}
          >
            <option value="">Choose a client</option>
            {clientList.map((c) => (
              <option key={c.client.customer_id} value={c.client.customer_id}>
                {c.client.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Technician" htmlFor="job-tech">
          <select
            id="job-tech"
            value={technicianId}
            onChange={(e) => setTechnicianId(e.target.value)}
            className={inputClass}
          >
            <option value="">Choose a technician</option>
            {technicians.map((t) => (
              <option key={t.user_id} value={t.user_id}>
                {t.display_name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Visit date" htmlFor="job-date">
          <input
            id="job-date"
            type="date"
            min={today || undefined}
            value={visitDate}
            onChange={(e) => setDate(e.target.value)}
            className={inputClass}
          />
        </Field>
        <Field label="Notes (optional)" htmlFor="job-notes">
          <textarea
            id="job-notes"
            maxLength={280}
            rows={3}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Quarterly service, ask for the facilities manager."
            className={`${inputClass} py-3`}
          />
        </Field>
        <Button
          type="submit"
          size="lg"
          className="w-full"
          disabled={add.isPending || !ready}
        >
          {add.isPending ? "Booking…" : "Book job"}
        </Button>
      </form>
    </Screen>
  );
}
