import { useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Radar,
  Play,
  Workflow,
  Check,
  CircleDashed,
  ShieldCheck,
} from "lucide-react";
import { cases, explain, type Scenario, type Result } from "./cases";
import "./style.css";

function App() {
  const [active, select] = useState<Scenario>("supported");
  const [result, setResult] = useState<Result>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  async function run() {
    setBusy(true);
    setError(false);
    setResult(undefined);
    try {
      const response = await fetch("/api/simulation/" + active);
      if (!response.ok) throw Error();
      const data: Result = await response.json();
      explain(data.decision);
      setResult(data);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <header>
        <Radar size={29} /> Tech Discovery Agent <small>Local simulation</small>
      </header>
      <main>
        <label>PHASE 01 &nbsp; / &nbsp; FOUNDATION</label>
        <h1>Evidence lab</h1>
        <p>
          See how the agent responds when sources agree, disagree or go missing.
        </p>
        <section>
          <article>
            <h2>Select a scenario</h2>
            {(Object.keys(cases) as Scenario[]).map((key) => (
              <button
                key={key}
                disabled={busy}
                aria-pressed={key === active}
                onClick={() => {
                  select(key);
                  setResult(undefined);
                  setError(false);
                }}
              >
                {cases[key][0]}
                <span>{cases[key][1]}</span>
              </button>
            ))}
            <button className="run" disabled={busy} onClick={run}>
              <Play size={16} />
              {busy ? "Running…" : "Run simulation"}
            </button>
          </article>
          <aside aria-live="polite">
            <h2>
              <Workflow /> Decision trace
            </h2>
            {(
              result?.trace ?? [
                "Find original source",
                "Find independent evidence",
                "Await decision",
              ]
            ).map((step, i) => (
              <div className="step" key={i}>
                {result ? <Check /> : <CircleDashed />}
                {step}
              </div>
            ))}
            <footer>
              <label>
                {result ? result.attempts + " LOOKUPS" : "SIMULATION"}
              </label>
              <p>
                {error
                  ? "Simulation failed. Check the local API and try again."
                  : result
                    ? explain(result.decision)
                    : "Run a scenario to inspect the workflow."}
              </p>
            </footer>
          </aside>
        </section>
        <p className="note">
          <ShieldCheck size={19} />
          Synthetic evidence only. Live collection, AI inference and publishing
          are off.
        </p>
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
