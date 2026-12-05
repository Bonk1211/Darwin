-- Private server persistence. Provision a separate LOGIN member of this NOLOGIN role privately.
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='darwin_runtime') THEN
    CREATE ROLE darwin_runtime NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
  END IF;
END $$;
CREATE SCHEMA darwin;
REVOKE ALL ON SCHEMA darwin FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA darwin REVOKE ALL ON TABLES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA darwin REVOKE ALL ON SEQUENCES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA darwin REVOKE ALL ON FUNCTIONS FROM PUBLIC;

CREATE TABLE darwin.schema_meta (
  singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
  version integer NOT NULL CHECK(version=1)
);
INSERT INTO darwin.schema_meta VALUES(true,1);
CREATE TABLE darwin.sessions (
  session_id text PRIMARY KEY CHECK(session_id ~ '^[A-Za-z0-9_-]{1,128}$'),
  branch_id text NOT NULL,
  scenario_id text NOT NULL,
  state jsonb NOT NULL CHECK(jsonb_typeof(state)='object'),
  revision bigint NOT NULL CHECK(revision BETWEEN 0 AND 9007199254740991),
  movement_seq bigint NOT NULL CHECK(movement_seq BETWEEN 0 AND 9007199254740991),
  last_event_id bigint NOT NULL DEFAULT 0 CHECK(last_event_id BETWEEN 0 AND 9007199254740991),
  label text,
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK(state->>'session_id'=session_id AND state->>'branch_id'=branch_id),
  CHECK((state->>'revision')::bigint=revision AND (state->>'movement_seq')::bigint=movement_seq)
);
CREATE TABLE darwin.creation_receipts (
  command_id text PRIMARY KEY,
  body_hash text NOT NULL,
  session_id text NOT NULL REFERENCES darwin.sessions
);
CREATE TABLE darwin.receipts (
  session_id text NOT NULL REFERENCES darwin.sessions,
  command_id text NOT NULL,
  body_hash text NOT NULL,
  receipt jsonb NOT NULL CHECK(jsonb_typeof(receipt)='object'),
  PRIMARY KEY(session_id,command_id),
  CHECK(receipt->>'command_id'=command_id)
);
CREATE TABLE darwin.events (
  session_id text NOT NULL REFERENCES darwin.sessions,
  event_id bigint NOT NULL CHECK(event_id BETWEEN 1 AND 9007199254740991),
  event jsonb NOT NULL CHECK(jsonb_typeof(event)='object'),
  generation_id text GENERATED ALWAYS AS (event->>'generation_id') STORED,
  scene_id text GENERATED ALWAYS AS (event->>'scene_id') STORED,
  PRIMARY KEY(session_id,event_id),
  CHECK(event->>'session_id'=session_id AND (event->>'event_id')::bigint=event_id)
);
CREATE TABLE darwin.generations (
  session_id text NOT NULL REFERENCES darwin.sessions,
  generation_id text NOT NULL,
  status text NOT NULL CHECK(status IN ('planning','selecting','awaiting_client','active','completed','rejected','failed','superseded')),
  parent_generation_id text,
  scene_id text,
  record jsonb NOT NULL CHECK(jsonb_typeof(record)='object'),
  dialogue_status jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(session_id,generation_id),
  FOREIGN KEY(session_id,parent_generation_id) REFERENCES darwin.generations(session_id,generation_id) DEFERRABLE INITIALLY DEFERRED,
  CHECK(record->>'generation_id'=generation_id AND record->>'status'=status)
);
CREATE INDEX generations_recovery ON darwin.generations(status) WHERE status IN ('planning','selecting','awaiting_client','active');
CREATE TABLE darwin.milestone_claims (
  session_id text NOT NULL REFERENCES darwin.sessions,
  milestone_id text NOT NULL,
  kind text NOT NULL,
  event_id bigint NOT NULL,
  generation_id text,
  PRIMARY KEY(session_id,milestone_id),
  FOREIGN KEY(session_id,event_id) REFERENCES darwin.events(session_id,event_id),
  FOREIGN KEY(session_id,generation_id) REFERENCES darwin.generations(session_id,generation_id)
);
CREATE INDEX milestones_unclaimed ON darwin.milestone_claims(session_id,event_id) WHERE generation_id IS NULL;
CREATE TABLE darwin.pending_triggers (
  session_id text PRIMARY KEY REFERENCES darwin.sessions,
  trigger jsonb CHECK(trigger IS NULL OR jsonb_typeof(trigger)='object')
);
CREATE TABLE darwin.preselection_snapshots (
  session_id text NOT NULL,
  generation_id text NOT NULL,
  state jsonb NOT NULL CHECK(jsonb_typeof(state)='object'),
  revision bigint NOT NULL CHECK(revision BETWEEN 0 AND 9007199254740991),
  last_event_id bigint NOT NULL CHECK(last_event_id BETWEEN 0 AND 9007199254740991),
  PRIMARY KEY(session_id,generation_id),
  FOREIGN KEY(session_id,generation_id) REFERENCES darwin.generations(session_id,generation_id),
  CHECK(state->>'session_id'=session_id AND (state->>'revision')::bigint=revision)
);
CREATE TABLE darwin.replay_receipts (
  source_session_id text NOT NULL REFERENCES darwin.sessions,
  command_id text NOT NULL,
  body_hash text NOT NULL,
  new_session_id text NOT NULL REFERENCES darwin.sessions,
  PRIMARY KEY(source_session_id,command_id)
);
CREATE TABLE darwin.scenes (
  session_id text NOT NULL,
  scene_id text NOT NULL,
  generation_id text NOT NULL,
  candidate_id text NOT NULL,
  recipe jsonb NOT NULL CHECK(jsonb_typeof(recipe)='object' AND octet_length(recipe::text)<=65536),
  status text NOT NULL CHECK(status IN ('awaiting_client','active','failed','superseded')),
  error_code text,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(session_id,scene_id),
  UNIQUE(session_id,scene_id,generation_id),
  FOREIGN KEY(session_id,generation_id) REFERENCES darwin.generations(session_id,generation_id),
  CHECK(recipe->>'scene_id'=scene_id AND recipe->>'generation_id'=generation_id AND recipe->>'candidate_id'=candidate_id)
);
ALTER TABLE darwin.generations ADD CONSTRAINT generation_scene_same_session
  FOREIGN KEY(session_id,scene_id,generation_id) REFERENCES darwin.scenes(session_id,scene_id,generation_id) DEFERRABLE INITIALLY DEFERRED;
CREATE INDEX scenes_recovery ON darwin.scenes(session_id,status) WHERE status IN ('awaiting_client','active');
ALTER TABLE darwin.events ADD CONSTRAINT event_generation_same_session
  FOREIGN KEY(session_id,generation_id) REFERENCES darwin.generations(session_id,generation_id) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE darwin.events ADD CONSTRAINT event_scene_same_session
  FOREIGN KEY(session_id,scene_id) REFERENCES darwin.scenes(session_id,scene_id) DEFERRABLE INITIALLY DEFERRED;
CREATE TABLE darwin.client_readiness (
  session_id text NOT NULL,
  scene_id text NOT NULL,
  client_id text NOT NULL,
  result jsonb NOT NULL CHECK(jsonb_typeof(result)='object'),
  generation_id text GENERATED ALWAYS AS (result->>'generation_id') STORED,
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(session_id,scene_id,client_id),
  FOREIGN KEY(session_id,scene_id,generation_id) REFERENCES darwin.scenes(session_id,scene_id,generation_id),
  CHECK(result->>'client_id'=client_id)
);

-- Every table is private and role-targeted. Runtime is trusted across demo sessions, not a browser identity.
DO $$ DECLARE tab text; browser_role text; BEGIN
  FOR tab IN SELECT tablename FROM pg_tables WHERE schemaname='darwin' LOOP
    EXECUTE format('ALTER TABLE darwin.%I ENABLE ROW LEVEL SECURITY',tab);
    EXECUTE format('ALTER TABLE darwin.%I FORCE ROW LEVEL SECURITY',tab);
    EXECUTE format('CREATE POLICY runtime_access ON darwin.%I TO darwin_runtime USING (true) WITH CHECK (true)',tab);
  END LOOP;
  FOREACH browser_role IN ARRAY ARRAY['anon','authenticated'] LOOP
    IF EXISTS(SELECT FROM pg_roles WHERE rolname=browser_role) THEN
      EXECUTE format('REVOKE ALL ON SCHEMA darwin FROM %I',browser_role);
      EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA darwin FROM %I',browser_role);
      EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA darwin REVOKE ALL ON TABLES FROM %I',browser_role);
      EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA darwin REVOKE ALL ON FUNCTIONS FROM %I',browser_role);
      EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA darwin REVOKE ALL ON SEQUENCES FROM %I',browser_role);
    END IF;
  END LOOP;
END $$;
REVOKE ALL ON ALL TABLES IN SCHEMA darwin FROM PUBLIC;
GRANT USAGE ON SCHEMA darwin TO darwin_runtime;
GRANT SELECT ON ALL TABLES IN SCHEMA darwin TO darwin_runtime;
GRANT INSERT ON darwin.sessions,darwin.creation_receipts,darwin.receipts,darwin.events,darwin.generations,
 darwin.milestone_claims,darwin.pending_triggers,darwin.preselection_snapshots,darwin.replay_receipts,darwin.scenes,darwin.client_readiness TO darwin_runtime;
GRANT UPDATE(state,revision,movement_seq,last_event_id) ON darwin.sessions TO darwin_runtime;
GRANT UPDATE(status,scene_id,record,dialogue_status) ON darwin.generations TO darwin_runtime;
GRANT UPDATE(generation_id) ON darwin.milestone_claims TO darwin_runtime;
GRANT UPDATE(trigger) ON darwin.pending_triggers TO darwin_runtime;
GRANT UPDATE(status,error_code) ON darwin.scenes TO darwin_runtime;
GRANT UPDATE(result,updated_at) ON darwin.client_readiness TO darwin_runtime;
