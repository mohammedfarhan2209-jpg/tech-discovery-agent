import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  ArrowUpRight,
  Bookmark,
  CheckCircle2,
  ChevronDown,
  CircleAlert,
  Compass,
  Layers,
  Telescope,
  FlaskConical,
  RefreshCw,
  Search,
  SlidersHorizontal,
  X,
  FileText,
  LogOut,
} from "lucide-react";
import { Cover, Waves } from "./Art";
import { Badge, Detail, Save } from "./Detail";
import { Lab } from "./Lab";
import {
  getJSON,
  loadReports,
  formatDate,
  filterReports,
  storageKey,
  defaults,
  type Health,
  type Report,
} from "./data";
import "./style.css";
import { LaunchBoard } from "./LaunchBoard";
import "./launch.css";
import { Research } from "./Catalog";
import { sources as names } from "./catalog";

const navigation = [
  ["discover", "Launches", Compass],
  ["research", "Research", Telescope],
  ["technologies", "Archive", Layers],
  ["saved", "Saved", Bookmark],
  ["activity", "Activity", Activity],
] as const;
function route() {
  const key = location.hash.slice(1);
  if (
    /^technologies(\/(pending|review|rejected|emerging|verified|assessed))?$/.test(
      key,
    )
  )
    return key;
  return ["research", "lab", "activity", "saved"].includes(key)
    ? key
    : "discover";
}

const phases: Record<string, string> = {
  scanning: "Scanning sources",
  cooldown: "Waiting for source cooldowns",
  backlog_wait: "Waiting for the next assessment batch",
  waiting: "Waiting for the next scan",
  assessing: "Assessing evidence",
  complete: "Assessment batch complete",
  partial: "Some assessments deferred",
  busy: "Another job is running",
  interrupted: "Previous job interrupted",
  error: "Worker error. Retrying in five minutes.",
  scan_failed: "Scan failed. Check the source results.",
  low_disk: "Paused because storage is low. Free space to resume.",
  model_unavailable: "Waiting for the local model",
};

function ActivityPage({ health: h }: { health: Health }) {
  return (
    <section className="activity">
      <h2>Source activity</h2>
      <p>Last successful scan · {formatDate(h.last_success, true)}</p>
      <div className="tablewrap">
        <table>
          <thead>
            <tr>
              <th>Source</th>
              <th>Added</th>
              <th>Duplicates</th>
              <th>Requests</th>
              <th>Last scan</th>
            </tr>
          </thead>
          <tbody>
            {h.sources.map((s) => (
              <tr key={s.name}>
                <th>{names[s.name] ?? s.name}</th>
                <td>{s.added ?? "—"}</td>
                <td>{s.duplicates ?? "—"}</td>
                <td>{s.requests ?? "—"}</td>
                <td>
                  {s.error ? (
                    <span className="warning">Failed · {s.error}</span>
                  ) : s.requests === null ? (
                    "No result"
                  ) : s.requests === 0 ? (
                    "Skipped"
                  ) : (
                    "Complete"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {h.launches && (
        <>
          <h2>Launch screening · last 30 days</h2>
          <p>
            {h.launches.items.length} listed · {h.launches.waiting} awaiting
            checks · {h.launches.total} recent leads
          </p>
        </>
      )}
      <h2>All archived leads</h2>
      <p>
        <a href="#technologies/pending">
          {h.counts.pending} awaiting assessment
        </a>{" "}
        · <a href="#technologies/review">{h.counts.review} under review</a> ·{" "}
        <a href="#technologies/rejected">{h.counts.rejected} rejected</a>
      </p>
      {h.methods && (
        <div className="processing-summary">
          <h3>Latest decision per candidate</h3>
          <p>
            {h.methods.screening} screened without AI · {h.methods.model} used
            the local model · {h.methods.memory} reused prior analysis
            {h.methods.unknown > 0 && " · " + h.methods.unknown + " unknown"}
          </p>
        </div>
      )}
      <h2>Agent schedule</h2>
      {h.scheduled && h.worker ? (
        <>
          <p>{phases[h.worker.phase] ?? "Worker starting"}</p>
          {h.next_scan && <p>Next scan · {formatDate(h.next_scan, true)}</p>}
          {h.worker.phase === "cooldown" && h.worker.assessment_due && (
            <p>
              Assessment eligible · {formatDate(h.worker.assessment_due, true)}
            </p>
          )}
          {h.worker.backlog && (
            <p>
              Backlog mode · {h.worker.batches ?? 0} of 16 batches started this
              cycle
            </p>
          )}
          {h.worker.backlog && h.worker.backlog_due && (
            <p>Next queue check · {formatDate(h.worker.backlog_due, true)}</p>
          )}
          {h.worker.assessed != null && (
            <p>
              Last batch · {h.worker.assessed} processed ·{" "}
              {h.worker.deferred ?? 0} deferred
            </p>
          )}
          {h.worker.updated && (
            <p>Last worker update · {formatDate(h.worker.updated, true)}</p>
          )}
        </>
      ) : (
        <p>Scans and assessments run manually.</p>
      )}
      <p>
        The scheduled agent checks Hacker News announcements and recent GitHub
        projects. Older research stays in the archive.
      </p>
    </section>
  );
}
function readSaved(): number[] {
  try {
    const value = JSON.parse(localStorage.getItem(storageKey) ?? "[]");
    return Array.isArray(value) ? value.filter(Number.isSafeInteger) : [];
  } catch {
    return [];
  }
}
function Dashboard() {
  const [page, setPage] = useState(route);
  const catalog = page.startsWith("technologies");
  const research = catalog;
  const [snapshot, setSnapshot] = useState<{
    health: Health;
    items: Report[];
  }>();
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState(false);
  const [revision, refresh] = useState(0);
  const [saved, setSaved] = useState(readSaved);
  const [temporary, setTemporary] = useState(false);
  const [selected, select] = useState<number>();
  const [filters, change] = useState(defaults);
  const [open, expand] = useState(false);
  const [limit, show] = useState(12);
  const search = useRef<HTMLInputElement>(null);
  function update(patch: Partial<typeof defaults>) {
    change((prev) => ({ ...prev, ...patch }));
    show(12);
  }
  useEffect(() => {
    const onHash = () => {
      setPage(route());
      select(undefined);
      change(defaults);
      expand(false);
      show(12);
      window.scrollTo(0, 0);
    };
    const sync = (e: StorageEvent) => {
      if (!e.key || e.key === storageKey) setSaved(readSaved());
    };
    window.addEventListener("hashchange", onHash);
    window.addEventListener("storage", sync);
    return () => {
      window.removeEventListener("hashchange", onHash);
      window.removeEventListener("storage", sync);
    };
  }, []);
  useEffect(() => {
    if (page === "lab") return;
    const control = new AbortController();
    const timer = setTimeout(() => control.abort(), 20000);
    let active = true;
    setBusy(true);
    const signal = control.signal;
    Promise.all([
      getJSON("/api/discovery/status", signal),
      loadReports("emerging", signal),
      loadReports("verified", signal),
    ])
      .then(([health, a, b]) => {
        if (!health.counts || !Array.isArray(health.sources)) throw Error();
        const items = [...a, ...b];
        if (
          new Set(items.map((r) => r.id)).size !== items.length ||
          a.length !== health.counts.emerging ||
          b.length !== health.counts.verified
        )
          throw Error();
        if (active) {
          setSnapshot({ health, items });
          setError(false);
        }
      })
      .catch(() => {
        if (active) setError(true);
      })
      .finally(() => {
        clearTimeout(timer);
        if (active) setBusy(false);
      });
    return () => {
      active = false;
      clearTimeout(timer);
      control.abort();
    };
  }, [revision, page === "lab"]);
  useEffect(() => {
    if (!snapshot?.health.scheduled || !["discover", "activity"].includes(page))
      return;
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible" && !busy)
        refresh((v) => v + 1);
    }, 60000);
    return () => window.clearInterval(timer);
  }, [page, snapshot?.health.scheduled, busy]);
  if (page === "lab") return <Lab />;
  const health = snapshot?.health;
  const items = snapshot?.items ?? [];
  const launches = health?.launches;
  const savedLaunches =
    launches?.items.filter((r) => saved.includes(r.id)) ?? [];
  const bookmarked = items.filter((r) => saved.includes(r.id));
  const feed = page === "saved" ? bookmarked : items;
  const filtered = filterReports(feed, filters);
  const current = items.find((r) => r.id === selected);
  const counts = health?.counts;
  const total = counts ? Object.values(counts).reduce((a, b) => a + b, 0) : 0;
  const savedTotal = bookmarked.length + savedLaunches.length;
  const stats =
    page === "discover"
      ? [
          ["Launches", launches?.items.length ?? 0],
          ["Screened", (launches?.total ?? 0) - (launches?.waiting ?? 0)],
          ["Queued", launches?.waiting ?? 0],
          [
            "Last 24h",
            launches?.items.filter(
              (i) =>
                Date.parse(i.source.date) >=
                Date.parse(launches.as_of) - 86400000,
            ).length ?? 0,
          ],
        ]
      : [
          ["Candidates", total],
          ["Processed", total - (counts?.pending ?? 0)],
          ["Emerging", counts?.emerging],
          ["Verified", counts?.verified],
        ];
  const noResults = !feed.length && page === "research";
  const hasFilter = !!(filters.date || filters.high || filters.category);
  const failed = health?.sources.filter((s) => s.error) ?? [];
  const scan = health?.latest;
  function toggle(id: number) {
    const next = saved.includes(id)
      ? saved.filter((k) => k !== id)
      : [...saved, id];
    setSaved(next);
    try {
      localStorage.setItem(storageKey, JSON.stringify(next));
      setTemporary(false);
    } catch {
      setTemporary(true);
    }
  }
  const reload = (
    <button
      className="refresh"
      disabled={busy}
      onClick={() => refresh((v) => v + 1)}
      title="Reload stored results"
    >
      <RefreshCw size={16} />
      {busy ? "Loading…" : "Refresh"}
    </button>
  );
  return (
    <div className="dashboard">
      <header className="top">
        <div className="wrap">
          <a className="brand" href="#discover">
            <img src="/radar.svg" alt="" width="35" />
            Tech Discovery <span>Agent</span>
          </a>
          <nav>
            {navigation.map(([id, label, Icon]) => (
              <a
                key={id}
                href={"#" + id}
                aria-current={page.split("/")[0] === id ? "page" : undefined}
              >
                <Icon size={17} />
                {label}
                {id === "saved" && !!savedTotal && <b>{savedTotal}</b>}
              </a>
            ))}
          </nav>
          <div className="tools">
            <a
              className="icon"
              href="#lab"
              aria-label="Evidence lab"
              title="Evidence lab"
            >
              <FlaskConical size={19} />
            </a>
            {reload}
            {document.body.dataset.private && (
              <form action="/auth/logout" method="post">
                <button className="icon" aria-label="Sign out" title="Sign out">
                  <LogOut size={18} />
                </button>
              </form>
            )}
          </div>
        </div>
      </header>
      <main className="wrap">
        <section className="hero">
          <Waves />
          <div className="intro">
            <div className="kicker">Technology intelligence</div>
            <h1>
              {catalog
                ? "Candidate archive"
                : page === "research"
                  ? "Research reports"
                  : page === "activity"
                    ? "Agent activity"
                    : page === "saved"
                      ? "Saved items"
                      : "New launches"}
            </h1>
            <div className="scan">
              <i
                className={
                  error || failed.length ? "warn" : health ? "" : "idle"
                }
              />
              {error
                ? "Refresh failed"
                : health
                  ? "Last scan · " +
                    (scan
                      ? formatDate(scan.finished ?? scan.started, true)
                      : "Not yet run")
                  : "Reading local data"}{" "}
              <span> / </span>{" "}
              {health?.scheduled
                ? "Scheduled"
                : health
                  ? "Manual mode"
                  : "Checking schedule"}
            </div>
          </div>
          <div className="stats">
            {stats.map(([name, value], i) => (
              <div key={name}>
                {page === "discover" ? (
                  <span>
                    <strong>{health ? value : "—"}</strong>
                    {name}
                  </span>
                ) : (
                  <a
                    href={
                      "#technologies" +
                      ["", "/assessed", "/emerging", "/verified"][i]
                    }
                  >
                    <strong>{health ? value : "—"}</strong>
                    {name}
                  </a>
                )}
              </div>
            ))}
          </div>
        </section>
        <div role="status" className="sr">
          {busy
            ? "Refreshing feed"
            : error
              ? "Refresh failed"
              : research
                ? "Research updated"
                : "Showing " + filtered.length + " reports"}
        </div>
        {error && (
          <div className="notice" role="alert">
            <CircleAlert size={18} />
            {snapshot
              ? "Refresh failed. Showing the previous results."
              : "Could not load research. Check the local API and database."}
            <button onClick={() => refresh((v) => v + 1)}>Retry</button>
          </div>
        )}
        {health &&
          (failed.length > 0 || (scan && scan.status !== "complete")) && (
            <div className="notice">
              <CircleAlert size={18} />
              Scan {scan?.status}.{" "}
              {failed.map((s) => names[s.name] ?? s.name).join(", ")}{" "}
              {page !== "activity" && <a href="#activity">View activity</a>}
            </div>
          )}
        {temporary && (
          <div className="notice">
            Bookmarks are temporary because this browser cannot save them.
          </div>
        )}
        {health && page === "activity" && <ActivityPage health={health} />}
        {research && (
          <Research
            route={page}
            reports={items}
            open={select}
            revision={revision}
          />
        )}
        {health &&
          (page === "discover" ||
            (page === "saved" && savedLaunches.length > 0)) && (
            <LaunchBoard
              key={page}
              items={page === "saved" ? savedLaunches : (launches?.items ?? [])}
              saved={saved}
              toggle={toggle}
              waiting={launches?.waiting ?? 0}
              health={health}
              isSaved={page === "saved"}
            />
          )}
        {health &&
          (page === "research" ||
            (page === "saved" &&
              (bookmarked.length > 0 || savedLaunches.length === 0))) && (
            <>
              <div className="toolbar">
                <div className="tabs">
                  {["all", "emerging", "verified"].map((kind) => (
                    <button
                      key={kind}
                      aria-pressed={filters.kind === kind}
                      onClick={() => update({ kind })}
                    >
                      {kind === "all"
                        ? "All signals"
                        : kind === "verified"
                          ? "Verified"
                          : "Emerging"}
                      <b>
                        {kind === "all"
                          ? feed.length
                          : feed.filter(
                              (r) => r.verified === (kind === "verified"),
                            ).length}
                      </b>
                    </button>
                  ))}
                </div>
                <div className="controls">
                  <label className="search">
                    <Search size={17} />
                    <input
                      type="text"
                      ref={search}
                      placeholder="Search signals…"
                      aria-label="Search signals"
                      value={filters.query}
                      onChange={(e) => update({ query: e.target.value })}
                    />
                    {filters.query && (
                      <button
                        className="icon"
                        aria-label="Clear search"
                        onClick={() => {
                          update({ query: "" });
                          search.current?.focus();
                        }}
                      >
                        <X size={16} />
                      </button>
                    )}
                  </label>
                  <button
                    className="filter"
                    aria-expanded={open}
                    data-active={hasFilter}
                    onClick={() => expand((v) => !v)}
                  >
                    <SlidersHorizontal size={16} /> Filters {hasFilter && "•"}
                    <ChevronDown size={14} />
                  </button>
                </div>
              </div>
              {open && (
                <div className="filters">
                  <label>
                    Category
                    <select
                      value={filters.category}
                      onChange={(e) => update({ category: e.target.value })}
                    >
                      <option value="">All categories</option>
                      {[...new Set(feed.map((i) => i.category))]
                        .sort()
                        .map((c) => (
                          <option key={c}>{c}</option>
                        ))}
                    </select>
                  </label>
                  <label>
                    Discovery date
                    <input
                      type="date"
                      value={filters.date}
                      onChange={(e) => update({ date: e.target.value })}
                    />
                  </label>
                  <label>
                    Sort by
                    <select
                      value={filters.sort}
                      onChange={(e) => update({ sort: e.target.value })}
                    >
                      <option value="new">Newest first</option>
                      <option value="old">Oldest first</option>
                      <option value="impact">Highest impact</option>
                    </select>
                  </label>
                  <label className="high">
                    <input
                      type="checkbox"
                      checked={filters.high}
                      onChange={(e) => update({ high: e.target.checked })}
                    />
                    Impact ≥ 75
                  </label>
                  <button onClick={() => update(defaults)}>
                    Reset filters
                  </button>
                </div>
              )}
              {page === "saved" && (
                <p className="hint">
                  Saved in this browser. Only currently available reports appear
                  here.
                </p>
              )}
              {!filtered.length && (
                <div className="empty">
                  {filters.kind === "verified" ? (
                    <CheckCircle2 />
                  ) : (
                    <Bookmark />
                  )}
                  <h2>
                    {!feed.length && page === "saved"
                      ? "No saved signals"
                      : noResults
                        ? "No signals available yet"
                        : filters.kind === "verified" &&
                            !feed.some((r) => r.verified)
                          ? "No verified discoveries yet"
                          : "No matching signals"}
                  </h2>
                  <p>
                    {!feed.length && page === "saved"
                      ? "Use the bookmark on a signal to save it here."
                      : noResults
                        ? total
                          ? "Browse the candidate list to see what the agent collected and why it made each decision."
                          : "New signals will appear here after the agent finds supporting evidence."
                        : filters.kind === "verified"
                          ? "Verification requires independent evidence and a passing score."
                          : "Try a different search or reset the filters."}
                  </p>
                  {noResults ? (
                    total ? (
                      <a href="#technologies">
                        Browse all {total} candidates →
                      </a>
                    ) : (
                      <a href="#activity">Check source activity</a>
                    )
                  ) : page === "saved" && !feed.length ? (
                    <a href="#research">Browse signals</a>
                  ) : (
                    <button onClick={() => update(defaults)}>
                      Show all signals
                    </button>
                  )}
                </div>
              )}
              <div className="cards">
                {filtered.slice(0, limit).map((r) => (
                  <article key={r.id}>
                    <button
                      className="read"
                      aria-label={"Open " + r.title}
                      onClick={() => select(r.id)}
                    >
                      <div className="visual">
                        <Cover id={r.id} />
                        <Badge verified={r.verified} />
                      </div>
                      <div className="copy">
                        <div className="meta">
                          <FileText size={14} />
                          {r.evidence[0]?.url.includes("arxiv.org/")
                            ? "arXiv"
                            : r.evidence[0]?.url.includes("github.com/")
                              ? "GitHub"
                              : "Research"}{" "}
                          <span>•</span> {r.category} <span>•</span>{" "}
                          {formatDate(r.discovered)}
                        </div>
                        <h2>{r.title}</h2>
                        <p>{r.analysis.explanation}</p>
                        <div className="view">
                          View analysis <ArrowUpRight size={16} />
                          {r.verified && (
                            <strong>
                              {r.scores?.overall.toFixed(1)} / 100
                            </strong>
                          )}
                        </div>
                      </div>
                    </button>
                    <Save
                      item={r}
                      saved={saved.includes(r.id)}
                      toggle={() => toggle(r.id)}
                    />
                  </article>
                ))}
              </div>
              {limit < filtered.length && (
                <button className="more" onClick={() => show(limit + 12)}>
                  Load more
                </button>
              )}
            </>
          )}
      </main>
      {current && (
        <Detail
          item={current}
          close={() => select(undefined)}
          saved={saved.includes(current.id)}
          toggle={() => toggle(current.id)}
        />
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<Dashboard />);
