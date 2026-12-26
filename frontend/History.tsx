import { useEffect, useState } from "react";
import { formatDate, getJSON, type Report } from "./data";

type Timeline = {
  total: number;
  assessments: {
    id: number;
    date: string;
    status: string;
    current: boolean;
    stage: string | null;
    version: string | null;
    recalled: boolean;
  }[];
  related: { label: string; date: string }[];
};

type Subject = Pick<Report, "id" | "assessment_id"> & {
  verified?: boolean;
  status?: string;
};
function Events({ report }: { report: Subject }) {
  const [data, setData] = useState<Timeline>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 10000);
    let active = true;
    getJSON("/api/history/" + report.id, controller.signal)
      .then((json: Timeline) => {
        if (!Array.isArray(json.assessments) || !Array.isArray(json.related))
          throw Error("Invalid history");
        if (active) setData(json);
      })
      .catch(() => {
        if (active) setFailed(true);
      })
      .finally(() => clearTimeout(timer));
    return () => {
      active = false;
      clearTimeout(timer);
      controller.abort();
    };
  }, [report.id]);
  if (failed)
    return (
      <p role="alert">History unavailable. Reopen this section to retry.</p>
    );
  if (!data) return <p role="status">Loading history…</p>;
  const latest = data.assessments[0];
  const stale =
    report.assessment_id &&
    (report.assessment_id !== latest?.id ||
      latest?.status !==
        (report.status ?? (report.verified ? "verified" : "emerging")));
  return (
    <>
      {stale && (
        <p role="alert">
          This report has changed. Close it and refresh the feed before relying
          on it.
        </p>
      )}
      <p>
        Showing {data.assessments.length} of {data.total} assessments, newest
        first.
      </p>
      <ol className="timeline">
        {data.assessments.map((item) => (
          <li key={item.id}>
            <b>
              {item.current ? "Latest" : "Previous"} · {item.status}
            </b>
            <p>
              {[formatDate(item.date, true), item.stage, item.version]
                .filter(Boolean)
                .join(" · ")}
            </p>
            {item.recalled && (
              <p>Reused the earlier analysis of this source.</p>
            )}
          </li>
        ))}
      </ol>
      {data.related.length > 0 && (
        <>
          <h4>Related versions and releases</h4>
          <p>
            Other observations of the same work do not count as independent
            evidence.
          </p>
          {data.related.map((item, i) => (
            <p key={i}>
              {item.label} · {formatDate(item.date)}
            </p>
          ))}
        </>
      )}
    </>
  );
}

export function History({ report }: { report: Subject }) {
  const [open, setOpen] = useState(false);
  return (
    <section>
      <details onToggle={(event) => setOpen(event.currentTarget.open)}>
        <summary>Assessment history</summary>
        {open && (
          <Events report={report} key={report.assessment_id ?? report.id} />
        )}
      </details>
    </section>
  );
}
