-- Audit store (G5). A separate database. The login `ns_audit` has INSERT and SELECT only.
-- Triggers block UPDATE, DELETE and TRUNCATE for every login, the table owner included.
-- Limit: the database superuser can drop a trigger. A store on the same host and Unix user is not WORM.
CREATE TABLE IF NOT EXISTS audit_line (
  seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  prev text NOT NULL UNIQUE,          -- UNIQUE: two appends on the same head cannot both win
  hash text NOT NULL UNIQUE,
  body jsonb NOT NULL,
  src_key text UNIQUE,                -- table:id of the shipped row, a second ship of it is refused
  at timestamptz NOT NULL DEFAULT now()
);
CREATE OR REPLACE FUNCTION audit_line_frozen() RETURNS trigger LANGUAGE plpgsql AS
$$ BEGIN RAISE EXCEPTION 'audit_line is append-only'; END $$;
DROP TRIGGER IF EXISTS audit_line_no_change ON audit_line;
CREATE TRIGGER audit_line_no_change BEFORE UPDATE OR DELETE ON audit_line
  FOR EACH ROW EXECUTE FUNCTION audit_line_frozen();
DROP TRIGGER IF EXISTS audit_line_no_truncate ON audit_line;
CREATE TRIGGER audit_line_no_truncate BEFORE TRUNCATE ON audit_line
  FOR EACH STATEMENT EXECUTE FUNCTION audit_line_frozen();
REVOKE ALL ON audit_line FROM PUBLIC;
GRANT INSERT, SELECT ON audit_line TO ns_audit;
GRANT USAGE ON SEQUENCE audit_line_seq_seq TO ns_audit;
