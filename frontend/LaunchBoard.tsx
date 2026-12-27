import { useState } from "react";
import {
  ArrowUpRight,
  ChevronDown,
  Radar,
  Search,
  SlidersHorizontal,
} from "lucide-react";
import { Save } from "./Detail";
import { link } from "./catalog";
import { type Axis, type Launch, type Health, formatDate } from "./data";

const axes: [Axis, string][] = [
  ["opportunity", "Opportunity"],
  ["impact", "Impact"],
  ["future_potential", "Future potential"],
];
type Sort = Axis | "date" | "overall";
function value(item: Launch, sort: Sort) {
  if (sort === "date") return Date.parse(item.source.date);
  return (sort === "overall" ? item.overall : item.ratings[sort].value) ?? -1;
}
function LaunchCard({
  item,
  saved,
  toggle,
}: {
  item: Launch;
  saved: boolean;
  toggle: () => void;
}) {
  const { source: s, ratings, overall } = item;
  const href = link(s.url);
  const github = s.kind === "GitHub release";
  return (
    <article className="launch-card">
      <div className="byline">
        <span>{s.kind}</span>
        {github ? "Released" : "Announced"} · {formatDate(s.date)}
      </div>
      <Save item={{ title: item.name }} saved={saved} toggle={toggle} />
      <div className="product">
        <div>
          <h3>{item.name}</h3>
          <p>{item.explanation}</p>
        </div>
        <div
          className="grade"
          aria-label={
            overall === null
              ? "Overall score unavailable"
              : "Overall score " + overall + " out of 100"
          }
        >
          <svg width="74" height="74" viewBox="0 0 74 74" aria-hidden="true">
            <circle
              cx="37"
              cy="37"
              r="33"
              fill="none"
              stroke="#e5ecfa"
              strokeWidth="5"
            />
            <circle
              cx="37"
              cy="37"
              r="33"
              fill="none"
              stroke="currentColor"
              strokeWidth="5"
              pathLength="100"
              strokeDasharray={(overall ?? 0) + " 100"}
              strokeLinecap="round"
              transform="rotate(-90 37 37)"
            />
          </svg>
          <b>{overall ?? "—"}</b>
          <span>Overall</span>
        </div>
      </div>
      <div className="metrics">
        {axes.map(([key, title]) => (
          <div key={key}>
            <span>{title}</span>
            <strong>{ratings[key].value ?? "Unknown"}</strong>
            <meter
              min="0"
              max="100"
              aria-label={title}
              value={ratings[key].value ?? 0}
              hidden={ratings[key].value === null}
            />
          </div>
        ))}
      </div>
      <details>
        <summary>
          Why these scores <ChevronDown size={16} />
        </summary>
        {axes.map(([key, title]) => (
          <p key={key}>
            <strong>
              {title} · {ratings[key].value ?? "Unknown"}
            </strong>
            {ratings[key].reason}
          </p>
        ))}
        <p>
          <strong>What’s uncertain</strong>
          {item.uncertainty}
        </p>
        <p>
          <strong>Source excerpt</strong>
          {s.heading}
          {s.heading !== s.description && " — " + s.description}
        </p>
        {s.detail && <p>{s.detail}</p>}
        <p>
          Assessed {formatDate(item.evaluated_at, true)}.{" "}
          {s.attention != null && (
            <>
              {s.attention} {github ? "GitHub stars" : "Hacker News points"} at
              assessment.{" "}
            </>
          )}
          Public attention alone cannot establish adoption.
        </p>
      </details>
      <footer>
        <span>Preliminary AI estimate</span>
        {href && (
          <a href={href} target="_blank" rel="noreferrer">
            {github ? "View release" : "View announcement"}{" "}
            <ArrowUpRight size={15} />
          </a>
        )}
      </footer>
    </article>
  );
}

export function LaunchBoard({
  items,
  saved,
  toggle,
  waiting,
  health,
  isSaved,
}: {
  items: Launch[];
  saved: number[];
  toggle: (id: number) => void;
  waiting: number;
  health: Health;
  isSaved: boolean;
}) {
  const [query, search] = useState("");
  const [sort, order] = useState<Sort>("opportunity");
  const [source, filter] = useState("");
  const [days, setDays] = useState(30);
  const cutoff = Date.parse(health.launches?.as_of ?? "") - days * 86400000;
  const [limit, more] = useState(12);
  const rows = items
    .filter(
      (r) =>
        (days === 30 || Date.parse(r.source.date) >= cutoff) &&
        (!source || source === r.source.kind) &&
        [r.name, r.explanation]
          .join(" ")
          .toLowerCase()
          .includes(query.trim().toLowerCase()),
    )
    .sort(
      (a, b) =>
        value(b, sort) - value(a, sort) || value(b, "date") - value(a, "date"),
    );
  const due = health.worker?.assessment_due ?? health.worker?.backlog_due;
  return (
    <section className="launches">
      <div className="launch-head">
        <h2>
          {isSaved ? "Saved launches" : "Launch watchlist"}{" "}
          <span>{rows.length}</span>
        </h2>
        {items.length > 0 && (
          <div className="launch-tools">
            <label className="search">
              <Search size={17} />
              <input
                type="search"
                aria-label="Find a technology"
                placeholder="Search launches…"
                value={query}
                onChange={(e) => search(e.target.value)}
              />
            </label>
            <select
              aria-label="Launch window"
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
            >
              <option value={1}>Last 24 hours</option>
              <option value={7}>Last 7 days</option>
              <option value={30}>Last 30 days</option>
            </select>
            <select
              aria-label="Launch source"
              value={source}
              onChange={(e) => filter(e.target.value)}
            >
              <option value="">All sources</option>
              {["Show HN", "Launch HN", "GitHub release"].map((title) => (
                <option key={title}>{title}</option>
              ))}
            </select>
            <label>
              <SlidersHorizontal size={15} />
              <select
                aria-label="Rank launches by"
                value={sort}
                onChange={(e) => order(e.target.value as Sort)}
              >
                {axes.map(([id, title]) => (
                  <option key={id} value={id}>
                    {title}
                  </option>
                ))}
                <option value="overall">Overall</option>
                <option value="date">Newest</option>
              </select>
            </label>
          </div>
        )}
      </div>
      {items.length > 0 ? (
        <>
          <details className="rubric">
            <summary>How early scores work</summary>
            <p>
              The local model estimates opportunity from the need and audience,
              impact from practical benefits, and future potential from
              feasibility, adoption signals and barriers. Limited = 25, moderate
              = 50, strong = 75 and exceptional = 100. The overall score
              averages three known ratings. Unknowns stay unscored.
            </p>
            <p>
              The feed covers announcements and first observed releases from the
              last 30 days. Dates refer to the source event. These estimates
              guide research and cannot predict widespread adoption.
            </p>
          </details>
          <div className="launch-grid">
            {rows.slice(0, limit).map((r) => (
              <LaunchCard
                key={r.id}
                item={r}
                saved={saved.includes(r.id)}
                toggle={() => toggle(r.id)}
              />
            ))}
          </div>
          {limit < rows.length && (
            <button className="more" onClick={() => more(limit + 12)}>
              Load more launches
            </button>
          )}
          {!rows.length && (
            <div className="empty">
              <h2>No matching launches</h2>
              <button
                onClick={() => {
                  search("");
                  filter("");
                  setDays(30);
                }}
              >
                Clear filters
              </button>
            </div>
          )}
        </>
      ) : (
        <div className="launch-empty">
          <Radar size={34} />
          <h3>
            {waiting
              ? waiting + " recent leads awaiting review"
              : "No qualifying launches yet"}
          </h3>
          <p>
            The agent looks for named products announced on Hacker News and new
            projects with a public GitHub release in the last 30 days. Each
            qualifying result shows what it does and its potential.
          </p>
          {health.scheduled && (
            <p>
              {health.worker?.phase === "assessing"
                ? "Checking launch evidence…"
                : due
                  ? "Next assessment eligible · " + formatDate(due, true)
                  : health.next_scan
                    ? "Next scan · " + formatDate(health.next_scan, true)
                    : "Check Activity for worker status."}
            </p>
          )}
          {!health.scheduled && <p>Scheduled discovery is off.</p>}
          <a href="#activity">
            View agent activity <ArrowUpRight size={16} />
          </a>
        </div>
      )}
    </section>
  );
}
