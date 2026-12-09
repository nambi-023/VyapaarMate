-- Identity, memberships and server-side sessions.
--
-- `users` gains credentials. `business_memberships` is the authority for which
-- business a user may act in and with which role; `users.business_id` stays for
-- compatibility but is no longer the access check. `branch_id` is carried now
-- and validated when branches arrive in 0003.

ALTER TABLE users ADD COLUMN email TEXT;
ALTER TABLE users ADD COLUMN password_hash TEXT;
ALTER TABLE users ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1;
ALTER TABLE users ADD COLUMN created_at TEXT;
ALTER TABLE users ADD COLUMN last_login_at TEXT;

-- Backfill existing rows before the unique index is created.
UPDATE users SET email = 'owner@local' WHERE id = (SELECT MIN(id) FROM users);
UPDATE users SET email = 'user' || id || '@local' WHERE email IS NULL;
UPDATE users
   SET created_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
 WHERE created_at IS NULL;

CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email
  ON users (lower(email))
  WHERE email IS NOT NULL;

CREATE TABLE IF NOT EXISTS business_memberships (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  business_id INTEGER NOT NULL REFERENCES businesses(id),
  role TEXT NOT NULL,
  branch_id INTEGER,
  is_default INTEGER NOT NULL DEFAULT 0,
  created_at TEXT,
  UNIQUE (user_id, business_id)
);

CREATE INDEX IF NOT EXISTS idx_memberships_business
  ON business_memberships (business_id);

INSERT INTO business_memberships (user_id, business_id, role, is_default, created_at)
SELECT u.id, u.business_id, u.role, 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
  FROM users u
 WHERE NOT EXISTS (
       SELECT 1 FROM business_memberships m
        WHERE m.user_id = u.id AND m.business_id = u.business_id
 );

CREATE TABLE IF NOT EXISTS sessions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  token_hash TEXT NOT NULL UNIQUE,
  user_id INTEGER NOT NULL REFERENCES users(id),
  business_id INTEGER NOT NULL REFERENCES businesses(id),
  branch_id INTEGER,
  csrf_token TEXT NOT NULL,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  revoked_at TEXT,
  last_seen_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions (user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_expiry ON sessions (expires_at);
