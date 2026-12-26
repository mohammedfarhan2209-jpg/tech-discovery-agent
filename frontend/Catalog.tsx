import { useEffect, useState } from "react";
import {
  ArrowUpRight,
  ChevronDown,
  Search,
  Lightbulb,
  Layers,
  X,
  Copy,
  Plus,
  Check,
} from "lucide-react";
import { History } from "./History";
import { formatDate, getJSON, type Report } from "./data";
import {
  type Candidate,
  type Idea,
  sources,
  labels,
  methodLabels,
  eligible,
  related,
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
  pair: number[];
  changePair: (ids: number[]) => void;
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
  const { route, revision } = props;
  const isIdeas = route === "ideas";
  const [rows, setRows] = useState<Candidate[]>();
  const [ideas, setIdeas] = useState<Idea[]>([]);
  const [failed, fail] = useState(false);
  const [retry, reload] = useState(0);
  useEffect(() => {
    const c = new AbortController();
    const timeout = setTimeout(() => c.abort(), 30000);
    let active = true;
    fail(false);
    Promise.all([
      loadCatalog(c.signal),
      isIdeas ? getJSON("/api/ideas", c.signal) : Promise.resolve([]),
    ])
      .then(([catalog, proposals]) => {
        if (!Array.isArray(proposals)) throw Error();
        if (active) {
          setRows(catalog);
          setIdeas(proposals);
        }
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
  }, [revision, retry, isIdeas]);
  if (failed)
    return (
      <div role="alert" className="notice">
        Could not load {isIdeas ? "ideas" : "technologies"}.{" "}
        <button onClick={() => reload(retry + 1)}>Retry</button>
      </div>
    );
  if (!rows)
    return (
      <p role="status" className="hint">
        Loading technologies…
      </p>
    );
  return isIdeas ? (
    <Ideas {...props} rows={rows} ideas={ideas} />
  ) : (
    <Catalog {...props} rows={rows} />
  );
}

function Catalog({
  rows,
  route,
  reports,
  open,
  pair,
  changePair,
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
  const selected = pair.filter((id) =>
    rows.some((r) => r.id === id && eligible(r)),
  );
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
        <a className="action" href="#ideas">
          <Lightbulb size={16} />
          {selected.length
            ? `Explore pair (${selected.length}/2)`
            : "Explore ideas"}
        </a>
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
            const picked = selected.includes(r.id);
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
                    {eligible(r) && (picked || selected.length < 2) ? (
                      <button
                        className="action"
                        aria-pressed={picked}
                        onClick={() =>
                          changePair(
                            picked
                              ? selected.filter((id) => id !== r.id)
                              : [...selected, r.id],
                          )
                        }
                      >
                        {picked ? <X size={15} /> : <Plus size={15} />}
                        {picked ? "Remove from pair" : "Add to pair"}
                      </button>
                    ) : null}
                    {selected.length > 0 && (
                      <a href="#ideas">Explore ideas →</a>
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

function Command({ ids }: { ids: number[] }) {
  const [state, set] = useState("Copy command");
  const command =
    "cd ~/tech-discovery-agent && .venv/bin/python -m backend.intelligence.ideas " +
    ids.join(" ");
  return (
    <div className="run-idea">
      <p>
        With the agent running in live mode, run this once in a second Ubuntu
        terminal. Then click Refresh to see the local AI’s proposal.
      </p>
      <code>{command}</code>
      <button
        className="action"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(command);
            set("Copied");
          } catch {
            set("Select and copy the command above");
          }
        }}
      >
        {state === "Copied" ? <Check size={15} /> : <Copy size={15} />}
        {state}
      </button>
    </div>
  );
}

function Ideas({
  rows,
  ideas,
  pair,
  changePair,
  reports,
  open,
}: Props & { rows: Candidate[]; ideas: Idea[] }) {
  const [tab, choose] = useState("Combinations");
  const options = rows.filter(eligible);
  const selected = pair
    .map((id) => options.find((r) => r.id === id))
    .filter((r): r is Candidate => !!r);
  const [first, second] = selected;
  const matches = first && !second ? related(options, first) : [];
  const combo = tab === "Combinations",
    startup = tab === "Startup ideas";
  const analysis = reports
    .filter((r) =>
      rows.some(
        (row) => row.id === r.id && row.assessment_id === r.assessment_id,
      ),
    )
    .filter((r) => {
      const text = startup
        ? r.analysis.business_hypothesis
        : r.analysis.barrier;
      return (
        (text && text.toLowerCase() !== "unknown") ||
        (!startup && r.verified && r.scores?.future_potential != null)
      );
    });
  const shown = ideas.filter((i) => combo || i.proposal.plausible);
  return (
    <section className="ideas">
      <div className="tabs">
        {["Combinations", "Startup ideas", "Future outlook"].map((name) => (
          <button
            key={name}
            aria-pressed={tab === name}
            onClick={() => choose(name)}
          >
            {name}
          </button>
        ))}
      </div>
      <p className="hint">
        These are hypotheses to investigate. A shared topic alone cannot
        establish compatibility, demand or future success.
      </p>
      {combo && (
        <div className="pair-box">
          <h2>Combine two technologies</h2>
          <p>
            Choose two leads here or add them from{" "}
            <a href="#technologies">Technologies</a>. Unassessed leads supply
            only a title and category.
          </p>
          <div className="pair-select">
            {[0, 1].map((i) => (
              <label key={i}>
                Technology {i + 1}
                <select
                  value={selected[i]?.id ?? ""}
                  disabled={i === 1 && !first}
                  onChange={(e) => {
                    const next = selected.map((r) => r.id);
                    next[i] = Number(e.target.value);
                    changePair(next.filter(Boolean));
                  }}
                >
                  <option value="">Choose a candidate</option>
                  {options
                    .filter((r) => r.id !== selected[1 - i]?.id)
                    .map((r) => (
                      <option key={r.id} value={r.id}>
                        #{r.id} · {r.title}
                      </option>
                    ))}
                </select>
                {selected[i] && <small>{selected[i].title}</small>}
              </label>
            ))}
          </div>
          {matches.length > 0 && (
            <div className="matches">
              <b>Related titles</b>
              {matches.map(({ row, match }) => (
                <button
                  key={row.id}
                  onClick={() => changePair([first.id, row.id])}
                >
                  <Plus size={15} />
                  {row.title} <small>Shared terms · {match.join(", ")}</small>
                </button>
              ))}
            </div>
          )}
          {first && second && (
            <Command
              ids={[first.id, second.id]}
              key={first.id + "-" + second.id}
            />
          )}
        </div>
      )}
      <div className="concepts">
        {shown.map((i) => {
          const a = rows.find((r) => r.id === i.ids[0]),
            b = rows.find((r) => r.id === i.ids[1]),
            p = i.proposal;
          if (!a || !b || !eligible(a) || !eligible(b)) return null;
          return (
            <section className="concept" key={i.ids.join("-")}>
              <small>
                Local AI · {p.plausible ? "Unverified idea" : "No clear fit"} ·{" "}
                {formatDate(i.created)}
              </small>
              <h2>
                {a.title} + {b.title}
              </h2>
              {p.plausible && (
                <p>
                  {combo
                    ? p.combination + " " + p.opportunity
                    : startup
                      ? p.opportunity
                      : p.outlook}
                </p>
              )}
              <h3>Uncertainty</h3>
              <p>{p.uncertainty}</p>
              {p.plausible && (
                <>
                  <h3>How to test it</h3>
                  <p>{p.experiment}</p>
                </>
              )}
              {[a, b].map((r) => (
                <div key={r.id}>
                  <small>
                    #{r.id} · {labels[r.status]}
                  </small>
                  <References row={r} />
                </div>
              ))}
            </section>
          );
        })}
        {!combo &&
          analysis.map((r) => (
            <section className="concept" key={r.id}>
              <small>
                From {r.verified ? "verified report" : "emerging signal"} ·{" "}
                {startup ? "Business hypothesis" : "Adoption outlook"}
              </small>
              <h2>{r.title}</h2>
              {!startup && r.verified && r.scores?.future_potential != null && (
                <h3>Future potential · {r.scores.future_potential}/100</h3>
              )}
              <p>
                {startup
                  ? r.analysis.business_hypothesis
                  : r.analysis.barrier &&
                    r.analysis.barrier.toLowerCase() !== "unknown" &&
                    "Barrier to adoption · " + r.analysis.barrier}
              </p>
              <button className="action" onClick={() => open(r.id)}>
                View analysis <ArrowUpRight size={15} />
              </button>
            </section>
          ))}
      </div>
      {!shown.length && (combo || !analysis.length) && (
        <div className="empty">
          <Lightbulb />
          <h2>
            {combo ? "No saved combinations yet" : "No supporting analysis yet"}
          </h2>
          <p>
            {combo
              ? "Choose a pair above to explore how they might work together."
              : "Ideas appear here when a report or a pair provides enough detail."}
          </p>
          {!combo && (
            <button onClick={() => choose("Combinations")}>
              Explore combinations
            </button>
          )}
        </div>
      )}
    </section>
  );
}
