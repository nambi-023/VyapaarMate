-- Identity, memberships and sessions. PostgreSQL variant of 0002_auth.sql.

ALTER TABLE users ADD COLUMN IF NOT EXISTS email TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS is_active INTEGER NOT NULL DEFAULT 1;
ALTER TABLE users ADD COLUMN IF NOT EXISTS created_at TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS last_login_at TEXT;

UPDATE users SET email = 'owner@local' WHERE id = (SELECT MIN(id) FROM users);
UPDATE users SET email = 'user' || id || '@local' WHERE email IS NULL;
UPDATE users
   SET created_at = to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"')
 WHERE created_at IS NULL;

CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email
  ON users (lower(email))
  WHERE email IS NOT NULL;

CREATE TABLE IF NOT EXISTS business_memberships (
  id BIGSERIAL PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES users(id),
  business_id BIGINT NOT NULL REFERENCES businesses(id),
  role TEXT NOT NULL,
  branch_id BIGINT,
  is_default INTEGER NOT NULL DEFAULT 0,
  created_at TEXT,
  UNIQUE (user_id, business_id)
);

CREATE INDEX IF NOT EXISTS idx_memberships_business
  ON business_memberships (business_id);

INSERT INTO business_memberships (user_id, business_id, role, is_default, created_at)
SELECT u.id, u.business_id, u.role, 1,
       to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"')
  FROM users u
 WHERE NOT EXISTS (
       SELECT 1 FROM business_memberships m
        WHERE m.user_id = u.id AND m.business_id = u.business_id
 );

CREATE TABLE IF NOT EXISTS sessions (
  id BIGSERIAL PRIMARY KEY,
  token_hash TEXT NOT NULL UNIQUE,
  user_id BIGINT NOT NULL REFERENCES users(id),
  business_id BIGINT NOT NULL REFERENCES businesses(id),
  branch_id BIGINT,
  csrf_token TEXT NOT NULL,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  revoked_at TEXT,
  last_seen_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions (user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_expiry ON sessions (expires_at);
