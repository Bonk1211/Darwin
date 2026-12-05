-- Additive private evidence; existing gameplay records and wire contracts are unchanged.
ALTER TABLE darwin.generations ADD COLUMN agent_run jsonb;
ALTER TABLE darwin.generations ADD COLUMN agent_narrative jsonb;
ALTER TABLE darwin.generations ADD CONSTRAINT agent_run_bounded CHECK
  (agent_run IS NULL OR (jsonb_typeof(agent_run)='object' AND octet_length(agent_run::text)<=65536));
ALTER TABLE darwin.generations ADD CONSTRAINT agent_narrative_bounded CHECK
  (agent_narrative IS NULL OR (jsonb_typeof(agent_narrative)='object' AND octet_length(agent_narrative::text)<=16384));
GRANT UPDATE(agent_run,agent_narrative) ON darwin.generations TO darwin_runtime;
ALTER TABLE darwin.schema_meta DROP CONSTRAINT schema_meta_version_check;
UPDATE darwin.schema_meta SET version=2;
ALTER TABLE darwin.schema_meta ADD CONSTRAINT schema_meta_version_check CHECK(version=2);
