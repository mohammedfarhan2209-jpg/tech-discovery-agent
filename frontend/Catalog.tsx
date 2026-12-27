import { useEffect, useState } from "react";
import { ArrowUpRight, ChevronDown, Search, Layers } from "lucide-react";
import { History } from "./History";
import { formatDate, type Report } from "./data";
import {
  type Candidate,
  sources,
  labels,
  methodLabels,
  link,
  filterCatalog,
  loadCatalog,
} from "./catalog";
import "./catalog.css";

type Props = {
  route: string;
  revision: number;
  reports: Report[];
  open: (id: number) => void;
};
const meaning: Record<string, string> = {
  "no supported primary source":
    "The agent could not match this lead to a supported primary source.",
  "metadata only":
    "Only bibliographic information was available. The agent needs a primary source to assess the claim.",
  "no independent replication":
    "The agent could not find a qualifying independent study.",
  routine: "The change was classified as routine.",
  stale: "The source was outside the assessment window.",
  "score audit failed":
    "The stored score failed its evidence checks and has been withheld.",
  "primary evidence unavailable":
    "The agent could not retrieve sufficient primary evidence.",
};
function References({ row }: { row: Candidate }) {
  return (
    <div className="references">
      {row.sources.map((s) => {
        const href = link(s.url);
        const name = sources[s.name] ?? s.name;
        return (
          <span key={s.name}>
            {href ? (
              <a href={href} target="_blank" rel="noreferrer">
                {name} <ArrowUpRight size={14} />
              </a>
            ) : (
              name
            )}{" "}
            · {formatDate(s.date)}
          </span>
        );
      })}
    </div>
  );
}

export function Research(props: Props) {
  const { revision } = props;
  const [rows, setRows] = useState<Candidate[]>();
  const [failed, fail] = useState(false);
  const [retry, reload] = useState(0);
  useEffect(() => {
    const c = new AbortController();
    const timeout = setTimeout(() => c.abort(), 30000);
    let active = true;
    fail(false);
    loadCatalog(c.signal)
      .then((catalog) => {
        if (active) setRows(catalog);
      })
      .catch(() => {
        if (active) fail(true);
      })
      .finally(() => clearTimeout(timeout));
    return () => {
      active = false;
      clearTimeout(timeout);
      c.abort();
    };
  }, [revision, retry]);
  if (failed)
    return (
      <div role="alert" className="notice">
        Could not load technologies.{" "}
        <button onClick={() => reload(retry + 1)}>Retry</button>
      </div>
    );
  if (!rows)
    return (
      <p role="status" className="hint">
        Loading technologies…
      </p>
    );
  return <Catalog {...props} rows={rows} />;
}

function Catalog({
  rows,
  route,
  reports,
  open,
}: Props & { rows: Candidate[] }) {
  const status = route.split("/")[1] || "all";
  function setStatus(value: string) {
    window.location.hash =
      value === "all" ? "technologies" : "technologies/" + value;
  }
  const [method, setMethod] = useState("");
  const [source, setSource] = useState("");
  const [query, setQuery] = useState("");
  const [limit, show] = useState(20);
  useEffect(() => show(20), [route]);
  const filtered = filterCatalog(rows, status, source, query, method);
  const counts: Record<string, number> = { all: rows.length };
  for (const row of rows) counts[row.status] = (counts[row.status] ?? 0) + 1;
  counts.assessed = rows.length - (counts.pending ?? 0);
  return (
    <section className="catalog">
      <div className="tabs">
        {Object.entries({ ...labels, assessed: "Processed" }).map(
          ([key, label]) => (
            <button
              key={key}
              aria-pressed={status === key}
              onClick={() => {
                setStatus(key);
                show(20);
              }}
            >
              {label} <b>{counts[key] ?? 0}</b>
            </button>
          ),
        )}
      </div>
      <div className="catalog-tools">
        <label className="search">
          <Search size={16} />
          <input
            type="search"
            aria-label="Search technologies"
            placeholder="Search titles, categories or reasons"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              show(20);
            }}
          />
        </label>
        <select
          className="filter"
          aria-label="Filter source"
          value={source}
          onChange={(e) => {
            setSource(e.target.value);
            show(20);
          }}
        >
          <option value="">All sources</option>
          {Object.entries(sources).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <select
          className="filter"
          aria-label="Filter processing method"
          value={method}
          onChange={(e) => {
            setMethod(e.target.value);
            show(20);
          }}
        >
          <option value="">All methods</option>
          {Object.entries(methodLabels).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
        <span role="status">{filtered.length} results</span>
      </div>
      {!filtered.length ? (
        <div className="empty">
          <Layers />
          <h2>
            {rows.length ? "No matching technologies" : "No candidates yet"}
          </h2>
          {rows.length ? (
            <button
              onClick={() => {
                setQuery("");
                setSource("");
                setMethod("");
                setStatus("all");
              }}
            >
              Clear filters
            </button>
          ) : (
            <a href="#activity">Check source activity</a>
          )}
        </div>
      ) : (
        <div className="records">
          {filtered.slice(0, limit).map((r) => {
            const report = reports.find(
              (x) => x.id === r.id && x.assessment_id === r.assessment_id,
            );
            const primary = r.preliminary && link(r.preliminary.url);
            return (
              <details key={r.id} className="record">
                <summary>
                  <span className="row-copy">
                    <small>
                      {r.sources.map((s) => sources[s.name]).join(" · ")} ·{" "}
                      {r.category} · {formatDate(r.discovered)}
                      {r.method && " · " + methodLabels[r.method]}
                    </small>
                    <strong>{r.title}</strong>
                  </span>
                  <span className={"state " + r.status}>
                    {labels[r.status]}
                  </span>
                  <ChevronDown size={18} />
                </summary>
                <div className="inside">
                  <p className="stamp">
                    Candidate #{r.id} · Discovered{" "}
                    {formatDate(r.discovered, true)}
                    {r.evaluated_at &&
                      " · Processed " + formatDate(r.evaluated_at, true)}
                    {r.model_calls != null && " · Model calls " + r.model_calls}
                  </p>
                  <p>
                    {r.status === "pending"
                      ? "Queued for assessment. The agent has not evaluated this lead yet."
                      : meaning[r.reason ?? ""] ||
                        r.reason ||
                        "No decision reason recorded."}
                  </p>
                  {r.primary_lookup === "arxiv_doi_match" && (
                    <p>The DOI and title matched an arXiv paper.</p>
                  )}
                  {r.primary_lookup === "crossref_metadata" && (
                    <p>
                      No unique, usable arXiv match was established for this
                      DOI.
                    </p>
                  )}
                  {primary && r.preliminary && (
                    <div className="hold">
                      <strong>Preliminary evidence · unverified</strong>
                      <blockquote>{r.preliminary.quote}</blockquote>
                      <a href={primary} target="_blank" rel="noreferrer">
                        Read the primary source ↗
                      </a>
                    </div>
                  )}
                  <References row={r} />
                  <div className="actions">
                    {report && (
                      <button className="action" onClick={() => open(r.id)}>
                        View analysis <ArrowUpRight size={15} />
                      </button>
                    )}
                  </div>
                  {r.assessment_id && (
                    <History
                      report={{
                        id: r.id,
                        assessment_id: r.assessment_id,
                        status: r.status,
                      }}
                    />
                  )}
                </div>
              </details>
            );
          })}
        </div>
      )}
      {limit < filtered.length && (
        <button className="more" onClick={() => show(limit + 20)}>
          Load more technologies
        </button>
      )}
    </section>
  );
}
