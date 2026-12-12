# Security Policy

## Reporting a vulnerability

Please report security issues privately through GitHub's private
vulnerability reporting on this repository (Security tab → Report a
vulnerability). Do not open a public issue for a security problem.

## Scope and known limits

This is a university course project: a single-user desktop app.

- Customer data is stored as plain text in a local SQLite file
  (`wedding_hall.db`). There is no encryption and no login; both
  were excluded from the approved course scope.
- No National IDs are stored anywhere in this edition.
- All SQL is parameterized and foreign keys are enforced.
- There is no network access, account, or external service to
  configure.

Reports about these documented limits are welcome as feature
requests, but they are known, accepted scope — not surprises.
