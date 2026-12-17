BEGIN;
CREATE TABLE scan_runs (
 id bigserial PRIMARY KEY,
 started timestamptz NOT NULL DEFAULT now(),
 finished timestamptz,
 status text NOT NULL DEFAULT 'running' CHECK(status IN ('running','complete','partial','failed','interrupted'))
);
CREATE TABLE source_state (
 name text PRIMARY KEY,
 checkpoint jsonb NOT NULL DEFAULT '{}',
 resume_at timestamptz,
 successes integer NOT NULL DEFAULT 0,
 failures integer NOT NULL DEFAULT 0
);
CREATE TABLE scan_results (
 run_id bigint REFERENCES scan_runs,
 source text REFERENCES source_state,
 added integer NOT NULL,
 duplicates integer NOT NULL,
 requests integer NOT NULL,
 error text,
 PRIMARY KEY(run_id,source)
);
CREATE TABLE candidates (
 id bigserial PRIMARY KEY,
 title text NOT NULL,
 category text NOT NULL,
 first_run bigint NOT NULL REFERENCES scan_runs,
 discovered timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE candidate_keys (
 fingerprint char(64) PRIMARY KEY,
 candidate_id bigint NOT NULL REFERENCES candidates
);
CREATE TABLE observations (
 source text REFERENCES source_state,
 external_id text,
 candidate_id bigint NOT NULL REFERENCES candidates,
 title text NOT NULL,
 url text NOT NULL,
 event_time timestamptz NOT NULL,
 run_id bigint NOT NULL REFERENCES scan_runs,
 PRIMARY KEY(source,external_id)
);
CREATE INDEX observations_candidate ON observations(candidate_id);
GRANT SELECT, INSERT ON scan_results, candidates, candidate_keys, observations TO discovery_app;
GRANT SELECT, INSERT, UPDATE ON scan_runs, source_state TO discovery_app;
GRANT USAGE ON SEQUENCE scan_runs_id_seq, candidates_id_seq TO discovery_app;
INSERT INTO schema_versions VALUES(2);
COMMIT;
