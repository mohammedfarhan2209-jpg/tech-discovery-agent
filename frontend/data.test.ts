import { afterEach, expect, test, vi } from "vitest";
import {
  defaults,
  filterReports,
  loadReports,
  localDate,
  sourceUrl,
  type Report,
} from "./data";

const one: Report = {
  id: 1,
  title: "Sample signal",
  category: "AI",
  discovered: "2025-05-02T10:00:00Z",
  evaluated_at: "2025-05-02T11:00:00Z",
  verified: false,
  evidence: [
    {
      title: "Paper",
      authors: ["Lina Sharma"],
      url: "https://arxiv.org/abs/2505.00001",
      kind: "primary",
      date: "2025-05-01",
    },
  ],
  analysis: { explanation: "New material" },
  reason: "no independent replication",
  scores: null,
};
const two: Report = {
  ...one,
  id: 2,
  category: "Energy",
  discovered: "2025-04-16T12:00:00Z",
  verified: true,
  scores: { overall: 85, impact: 75 },
};
const match = (f: Partial<typeof defaults>) =>
  filterReports([one, two], { ...defaults, ...f }).map((x) => x.id);
test("verified and impact filters exclude unscored signals", () => {
  expect(match({ kind: "verified" })).toEqual([2]);
  expect(match({ kind: "emerging", high: true })).toEqual([]);
  expect(match({ high: true })).toEqual([2]);
  expect(match({ sort: "impact" })).toEqual([2, 1]);
});
test("search and category combine with the browser-local discovery day", () => {
  expect(
    match({
      query: " SHARMA ",
      category: "AI",
      date: localDate(one.discovered),
    }),
  ).toEqual([1]);
  expect(match({ date: localDate(two.discovered), category: "AI" })).toEqual(
    [],
  );
  expect(match({ sort: "old" })).toEqual([2, 1]);
});
test("source links block unsupported hosts and credentials", () => {
  for (const u of [
    "javascript:alert(1)",
    "http://arxiv.org",
    "https://arxiv.org.example.org",
    "https://me@github.com",
    "https://doi.org:8080",
  ])
    expect(sourceUrl(u)).toBeUndefined();
  expect(sourceUrl(one.evidence[0].url)).toEqual(one.evidence[0].url);
});
afterEach(() => vi.unstubAllGlobals());
test("cursor pagination fetches the next page and refuses duplicate IDs", async () => {
  const batch = Array.from({ length: 100 }, (_, i) => ({ ...one, id: i + 1 }));
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(Response.json(batch))
    .mockResolvedValueOnce(Response.json([{ ...one, id: 101 }]));
  vi.stubGlobal("fetch", fetch);
  expect(
    await loadReports("emerging", new AbortController().signal),
  ).toHaveLength(101);
  expect(fetch.mock.calls[1][0]).toContain("after=100");
  fetch.mockResolvedValueOnce(Response.json([one, one]));
  await expect(
    loadReports("emerging", new AbortController().signal),
  ).rejects.toThrow();
});
test("an emerging record returned by the verified endpoint fails closed", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json([one])));
  await expect(
    loadReports("verified", new AbortController().signal),
  ).rejects.toThrow();
});
