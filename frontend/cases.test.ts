import { test, expect } from "vitest";
import { explain } from "./cases";
test("unknown decisions fail closed", () =>
  expect(() => explain("Publish")).toThrow());
test("supported claims still need analysis", () =>
  expect(explain("Ready for analysis")).toContain("pending"));
