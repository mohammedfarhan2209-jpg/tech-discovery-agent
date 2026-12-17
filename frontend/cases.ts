export const cases = {
  supported: [
    "Independent support",
    "A second source supports the original claim.",
  ],
  missing: ["Missing evidence", "The second lookup returns no evidence."],
  conflict: ["Conflicting reports", "The sources disagree about the claim."],
} as const;
export type Scenario = keyof typeof cases;
export type Result = { decision: string; trace: string[]; attempts: number };
export function explain(decision: string) {
  switch (decision) {
    case "Ready for analysis":
      return "Two distinct sources found. Technical analysis is still pending.";
    case "Review conflict":
      return "The claim needs review before analysis can continue.";
    case "Defer":
      return "Lookup limit reached. Wait for further evidence.";
    default:
      throw Error("Unknown decision");
  }
}
