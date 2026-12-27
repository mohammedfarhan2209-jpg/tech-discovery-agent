import { getJSON, sourceUrl } from "./data";

export const sources: Record<string, string> = {
  arxiv: "arXiv",
  crossref: "Crossref",
  github: "GitHub",
  hn: "Hacker News",
};
export const labels = {
  all: "All",
  pending: "Awaiting assessment",
  review: "Under review",
  rejected: "Rejected",
  emerging: "Emerging",
  verified: "Verified",
} as const;
export type Status = Exclude<keyof typeof labels, "all">;
export const methodLabels = {
  screening: "Screening only",
  model: "Local AI called",
  memory: "Reused analysis",
  unknown: "Method unknown",
};
export type Candidate = {
  id: number;
  title: string;
  category: string;
  discovered: string;
  assessment_id: number | null;
  evaluated_at: string | null;
  reason: string | null;
  model_calls: number | null;
  method?: keyof typeof methodLabels | null;
  primary_lookup?: string | null;
  preliminary?: { quote: string; url: string } | null;
  status: Status;
  sources: { name: string; date: string; url: string | null }[];
};
export function link(url: string | null) {
  if (!url) return;
  if (/^https:\/\/news\.ycombinator\.com\/item\?id=\d+$/.test(url)) return url;
  return sourceUrl(url);
}

export async function loadCatalog(signal: AbortSignal) {
  const rows: Candidate[] = [];
  for (;;) {
    const after = rows.at(-1)?.id ?? 0;
    const batch: Candidate[] = await getJSON(
      "/api/candidates?limit=100&after=" + after,
      signal,
    );
    if (!Array.isArray(batch) || batch.length > 100) throw Error();
    for (const r of batch) {
      if (
        !Number.isSafeInteger(r.id) ||
        r.id <= (rows.at(-1)?.id ?? 0) ||
        !Array.isArray(r.sources) ||
        !Object.hasOwn(labels, r.status) ||
        !Number.isFinite(Date.parse(r.discovered))
      )
        throw Error();
      rows.push(r);
    }
    if (batch.length < 100) return rows.reverse();
  }
}

export function filterCatalog(
  rows: Candidate[],
  status: string,
  source: string,
  q: string,
  method = "",
) {
  const term = q.trim().toLowerCase();
  return rows.filter(
    (r) =>
      (status === "all" ||
        (status === "assessed" && r.status !== "pending") ||
        r.status === status) &&
      (!method || r.method === method) &&
      (!source || r.sources.some((s) => s.name === source)) &&
      (!term ||
        [
          r.title,
          r.category,
          r.reason,
          ...r.sources.map((s) => sources[s.name]),
        ]
          .join(" ")
          .toLowerCase()
          .includes(term)),
  );
}
