import { useNavigate, useParams } from "react-router";
import { ErrorBanner, Loading, Screen } from "../components/ui";
import { ChangeComposer } from "../features/worker/change-composer";
import { useCreateChange, useJob } from "../features/worker/api";

/** Writing a change by hand, for noisy sites. Saving opens the new change. */
export function NewChangeScreen() {
  const { jobId = "" } = useParams();
  const navigate = useNavigate();
  const jobQuery = useJob(jobId);
  const createChange = useCreateChange();
  const job = jobQuery.data;

  return (
    <Screen back="/" title="Write the change">
      <p className="text-sm text-ink-soft">
        {job ? `${job.agreement.title} · ${jobId}. ` : ""}
        Talking to Accord fills this in for you; this is for when it&rsquo;s too
        loud to talk.
      </p>
      <ErrorBanner error={jobQuery.error ?? createChange.error} />
      {jobQuery.isPending && <Loading label="Loading the job…" />}
      {job && (
        <section className="rounded-2xl card p-5">
          <ChangeComposer
            mode="create"
            rateLines={job.rate_card.lines}
            clauses={job.agreement_version.clauses}
            pending={createChange.isPending}
            onSubmit={(slots) =>
              void createChange.mutateAsync({ jobId, slots }).then((created) =>
                navigate(`/changes/${created.change.change_id}`, {
                  replace: true,
                }),
              )
            }
            onCancel={() => navigate("/")}
          />
        </section>
      )}
    </Screen>
  );
}
