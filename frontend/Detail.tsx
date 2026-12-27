import { History } from "./History";
import { useEffect, useRef } from "react";
import { ArrowUpRight, Bookmark, BadgeCheck, Radio, X } from "lucide-react";
import { formatDate, sourceUrl, type Report } from "./data";

export function Badge({ verified }: { verified: boolean }) {
  return (
    <span className={"badge " + (verified ? "verified" : "")}>
      {verified ? <BadgeCheck size={14} /> : <Radio size={14} />}
      {verified ? "Verified" : "Emerging"}
    </span>
  );
}

export function Save({
  item,
  saved,
  toggle,
}: {
  item: Pick<Report, "title">;
  saved: boolean;
  toggle: () => void;
}) {
  const action = saved ? "Remove bookmark" : "Save";
  return (
    <button
      className="icon save"
      aria-label={action + " " + item.title}
      title={action}
      aria-pressed={saved}
      onClick={toggle}
    >
      <Bookmark size={18} fill={saved ? "currentColor" : "none"} />
    </button>
  );
}

const words = (s: string) => s.replaceAll("_", " ");
export function Detail({
  item: r,
  saved,
  toggle,
  close,
}: {
  item: Report;
  saved: boolean;
  toggle: () => void;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!;
    d.showModal();
    return () => d.close();
  }, []);
  const plan = r.research_plan;
  const search = r.replication_search;
  return (
    <dialog
      ref={ref}
      aria-labelledby="detail-title"
      onCancel={close}
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div>
        <div className="dialogbar">
          <Badge verified={r.verified} />
          <Save item={r} saved={saved} toggle={toggle} />
          <button
            className="icon"
            onClick={close}
            aria-label="Close details"
            autoFocus
          >
            <X size={20} />
          </button>
        </div>
        <div className="detail">
          <h2 id="detail-title">{r.title}</h2>
          <div className="meta">
            {r.category} · {r.analysis.stage} · Discovered{" "}
            {formatDate(r.discovered)} · Assessed {formatDate(r.evaluated_at)}
          </div>
          <p>{r.analysis.explanation}</p>
          {!r.verified && (
            <div className="hold">
              <strong>Awaiting verification</strong>
              <p>
                The agent found no independent replication. This signal has no
                score.
              </p>
              {search && (
                <p>
                  Searches run {search.searches} · Paper versions screened{" "}
                  {search.unique_versions_screened}
                </p>
              )}
              {plan && (
                <>
                  <h4>Evidence still needed</h4>
                  <ul>
                    {plan.needed.map((x) => (
                      <li key={x}>{words(x)}</li>
                    ))}
                  </ul>
                  {!!plan.missing_primary_topics.length && (
                    <details>
                      <summary>Missing topics in the primary source</summary>
                      <p>{plan.missing_primary_topics.map(words).join(", ")}</p>
                    </details>
                  )}
                </>
              )}
            </div>
          )}
          {r.verified && r.scores && (
            <section>
              <h3>Score breakdown</h3>
              {Object.entries(r.scores).map(([k, v]) => (
                <div key={k} className="score">
                  <span>{words(k)}</span>
                  <meter min="0" max="100" value={v} />
                  {Number(v.toFixed(2))}
                </div>
              ))}
              <details>
                <summary>Ratings and supporting evidence</summary>
                {Object.entries(r.reasoning?.indicators ?? {}).map(
                  ([key, x]) => (
                    <div key={key}>
                      <h4>
                        {words(key)} · {x.value}/4
                      </h4>
                      <p>{x.reason}</p>
                      <blockquote>
                        {x.excerpt} [{x.source + 1}]
                      </blockquote>
                    </div>
                  ),
                )}
              </details>
            </section>
          )}
          <section>
            <h3>Agent analysis</h3>
            {Object.entries({
              change: "What changed",
              mechanism: "How it works",
              application: "Applications",
              baseline: "Comparison baseline",
              advantage: "Reported advantage",
              limitation: "Limitations",
              barrier: "Barriers",
              business_hypothesis: "Business hypothesis",
            }).map(
              ([key, label]) =>
                r.analysis[key] && (
                  <div key={key}>
                    <h4>{label}</h4>
                    <p>{r.analysis[key]}</p>
                  </div>
                ),
            )}
          </section>
          <History report={r} />
          <section>
            <h3>Sources</h3>
            {r.analysis.support && (
              <blockquote>{r.analysis.support} [1]</blockquote>
            )}
            {r.evidence.map((e, i) => {
              const link = sourceUrl(e.url);
              return (
                <div key={i} className="source">
                  <b>
                    [{i + 1}]{" "}
                    {e.kind === "primary"
                      ? "Primary source"
                      : "Independent study"}{" "}
                    · {formatDate(e.date)}
                  </b>
                  {link ? (
                    <a href={link} target="_blank" rel="noreferrer">
                      {e.title} <ArrowUpRight size={15} />
                    </a>
                  ) : (
                    <p>{e.title}</p>
                  )}
                  <p>{e.authors.join(", ")}</p>
                </div>
              );
            })}
          </section>
        </div>
      </div>
    </dialog>
  );
}
