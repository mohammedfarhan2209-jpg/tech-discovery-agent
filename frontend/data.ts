export type Evidence = {
  url: string;
  title: string;
  date: string;
  authors: string[];
  kind: string;
};
export type Report = {
  assessment_id?: number;
  id: number;
  title: string;
  category: string;
  discovered: string;
  evaluated_at: string;
  verified: boolean;
  evidence: Evidence[];
  analysis: Record<string, string>;
  reason: string;
  research_plan?: { needed: string[]; missing_primary_topics: string[] };
  replication_search?: {
    searches: number;
    unique_versions_screened: number;
    named_claims: number;
  };
  scores: Record<string, number> | null;
  reasoning?: {
    indicators: Record<
      string,
      { reason: string; value: number; source: number; excerpt: string }
    >;
  };
};
export type Axis = "opportunity" | "impact" | "future_potential";
export type Launch = {
  id: number;
  name: string;
  explanation: string;
  uncertainty: string;
  overall: number | null;
  evaluated_at: string;
  source: {
    kind: string;
    date: string;
    heading: string;
    description: string;
    detail?: string;
    attention: number | null;
    url: string;
  };
  ratings: Record<Axis, { value: number | null; reason: string }>;
};
export type Health = {
  launches?: { as_of: string; total: number; waiting: number; items: Launch[] };
  methods?: Record<"screening" | "model" | "memory" | "unknown", number>;
  scheduled?: boolean;
  next_scan?: string | null;
  worker?: {
    phase: string;
    updated: string;
    assessment_due: string | null;
    backlog?: boolean;
    backlog_due?: string | null;
    batches?: number;
    assessed: number | null;
    deferred: number | null;
  } | null;
  last_success: string | null;
  latest: { status: string; started: string; finished: string | null } | null;
  counts: {
    pending: number;
    review: number;
    emerging: number;
    verified: number;
    rejected: number;
  };
  sources: {
    name: string;
    requests: number | null;
    duplicates: number | null;
    added: number | null;
    error: string | null;
    resume_at: string | null;
  }[];
};
export const storageKey = "tda.saved.v1";
export const defaults = {
  query: "",
  category: "",
  date: "",
  high: false,
  sort: "new",
  kind: "all",
};
export function localDate(iso: string) {
  const d = new Date(iso);
  return [
    d.getFullYear(),
    String(d.getMonth() + 1).padStart(2, "0"),
    String(d.getDate()).padStart(2, "0"),
  ].join("-");
}
export function formatDate(iso: string | null, time = false) {
  if (!iso) return "Not yet";
  return new Intl.DateTimeFormat("en-US", {
    day: "numeric",
    month: "short",
    year: "numeric",
    ...(time ? { hour: "numeric", minute: "2-digit" } : {}),
  }).format(new Date(iso));
}
export function filterReports(items: Report[], f: typeof defaults) {
  const q = f.query.trim().toLowerCase();
  return items
    .filter(
      (r) =>
        (f.kind === "all" || r.verified === (f.kind === "verified")) &&
        (!f.category || r.category === f.category) &&
        (!f.date || localDate(r.discovered) === f.date) &&
        (!f.high || (r.verified && (r.scores?.impact ?? 0) >= 75)) &&
        (!q ||
          [
            r.title,
            r.category,
            r.analysis.explanation,
            r.analysis.application,
            ...r.evidence.flatMap((e) => [e.url, ...e.authors]),
          ]
            .join(" ")
            .toLowerCase()
            .includes(q)),
    )
    .sort((a, b) => {
      const delta =
        Date.parse(b.discovered) - Date.parse(a.discovered) || b.id - a.id;
      if (f.sort === "impact")
        return (b.scores?.impact ?? -1) - (a.scores?.impact ?? -1) || delta;
      return f.sort === "old" ? -delta : delta;
    });
}
export function sourceUrl(url: string) {
  try {
    const u = new URL(url);
    if (
      u.protocol === "https:" &&
      !u.username &&
      !u.password &&
      !u.port &&
      ["arxiv.org", "github.com", "doi.org"].includes(u.hostname)
    )
      return u.href;
  } catch {
    /* Untrusted evidence is always rendered as text. */
  }
}
export async function getJSON(path: string, signal: AbortSignal) {
  const response = await fetch(path, { signal, cache: "no-store" });
  if (response.status === 401 && document.body.dataset.private)
    window.location.replace("/");
  if (!response.ok) throw Error("Request failed");
  const data = await response.json();
  if (!data || data.error) throw Error("Unavailable");
  return data;
}
export async function loadReports(
  kind: "verified" | "emerging",
  signal: AbortSignal,
) {
  const rows: Report[] = [];
  for (;;) {
    const after = rows.at(-1)?.id ?? 0;
    const page: Report[] = await getJSON(
      "/api/intelligence/" + kind + "?limit=100&after=" + after,
      signal,
    );
    if (!Array.isArray(page) || page.length > 100) throw Error("Invalid page");
    for (const row of page) {
      if (
        !Number.isSafeInteger(row.id) ||
        row.id <= (rows.at(-1)?.id ?? 0) ||
        row.verified !== (kind === "verified") ||
        !row.analysis ||
        !Array.isArray(row.evidence) ||
        !Number.isFinite(Date.parse(row.discovered))
      )
        throw Error("Invalid assessment");
      rows.push(row);
    }
    if (page.length < 100) return rows;
  }
}
