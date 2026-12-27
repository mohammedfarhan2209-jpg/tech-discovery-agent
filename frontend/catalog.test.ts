import { test, expect, vi, afterEach } from "vitest";
import { filterCatalog, loadCatalog, link, type Candidate } from "./catalog";

const a: Candidate = {
  id: 1,
  assessment_id: null,
  discovered: "2026-01-01",
  evaluated_at: null,
  title: "Battery controller",
  category: "Energy",
  status: "pending",
  sources: [{ name: "crossref", date: "2026-01-01", url: null }],
  reason: null,
  model_calls: null,
};
const b: Candidate = {
  ...a,
  id: 2,
  title: "Battery load testing",
  status: "review",
  reason: "metadata only",
};
const c: Candidate = {
  ...a,
  id: 3,
  title: "Battery maintenance",
  status: "rejected",
};
test("combines status, origin and text filters", () => {
  expect(filterCatalog([a, b, c], "assessed", "", "")).toEqual([b, c]);
  expect(filterCatalog([a, b, c], "all", "crossref", "METADATA")).toEqual([b]);
  expect(filterCatalog([a, b, c], "pending", "github", "")).toEqual([]);
});
test("filters launches by actual assessment method", () => {
  const scored = { ...b, method: "model" as const };
  expect(filterCatalog([a, scored, c], "all", "", "", "model")).toEqual([
    scored,
  ]);
});
test("only the canonical HN discussion is linked", () => {
  expect(link("https://news.ycombinator.com/item?id=22")).toBeDefined();
  expect(
    link("https://news.ycombinator.com/item?id=22&go=bad"),
  ).toBeUndefined();
  expect(link("javascript:alert(1)")).toBeUndefined();
});
afterEach(() => vi.unstubAllGlobals());
test("pagination continues beyond 100 and rejects repeated candidate IDs", async () => {
  const batch = Array.from({ length: 100 }, (_, i) => ({ ...a, id: i + 1 }));
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(Response.json(batch))
    .mockResolvedValueOnce(Response.json([{ ...a, id: 101 }]));
  vi.stubGlobal("fetch", fetch);
  const all = await loadCatalog(new AbortController().signal);
  expect(all).toHaveLength(101);
  expect(all[0].id).toBe(101);
  expect(fetch.mock.calls[1][0]).toContain("after=100");
  fetch.mockResolvedValueOnce(Response.json([a, a]));
  await expect(loadCatalog(new AbortController().signal)).rejects.toThrow();
});
