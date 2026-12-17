BEGIN;
CREATE EXTENSION vector;
REVOKE ALL ON DATABASE discovery FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
CREATE ROLE discovery_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 8;
GRANT CONNECT ON DATABASE discovery TO discovery_app;
CREATE TABLE sources (id serial PRIMARY KEY, name varchar(100) UNIQUE NOT NULL);
CREATE TABLE evidence (
  id serial PRIMARY KEY,
  source_id integer NOT NULL REFERENCES sources(id),
  external_id varchar(512) NOT NULL,
  retrieved_at timestamptz NOT NULL DEFAULT now(),
  embedding vector,
  UNIQUE(source_id, external_id)
);
GRANT SELECT, INSERT, UPDATE ON sources, evidence TO discovery_app;
GRANT USAGE ON SEQUENCE sources_id_seq, evidence_id_seq TO discovery_app;
CREATE TABLE schema_versions (version integer PRIMARY KEY);
INSERT INTO schema_versions VALUES (1);
COMMIT;
