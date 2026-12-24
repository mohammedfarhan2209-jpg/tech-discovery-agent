BEGIN;
CREATE TABLE assessments (
 id bigserial PRIMARY KEY,
 candidate_id bigint NOT NULL REFERENCES candidates(id),
 input_hash char(64) NOT NULL,
 evaluated_at timestamptz NOT NULL DEFAULT now(),
 decision text NOT NULL CHECK(decision IN ('publish','reject','review')),
 report jsonb NOT NULL,
 UNIQUE(candidate_id,input_hash)
);
CREATE INDEX assessments_history ON assessments(candidate_id,evaluated_at DESC);
CREATE TABLE research_checkpoints (
 source text PRIMARY KEY REFERENCES source_state(name),
 available_at timestamptz NOT NULL
);
GRANT SELECT,INSERT ON assessments TO discovery_app;
GRANT USAGE ON SEQUENCE assessments_id_seq TO discovery_app;
GRANT SELECT,INSERT,UPDATE ON research_checkpoints TO discovery_app;
INSERT INTO schema_versions VALUES(3);
COMMIT;
