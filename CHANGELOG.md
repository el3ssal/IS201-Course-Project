# Changelog

All notable changes to this project are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- Arabic README (`README.ar.md`) mirroring the English one.
- Dual license MIT OR Apache-2.0 (`LICENSE-MIT`, `LICENSE-APACHE`).
- Community files: `SECURITY.md`, `CODE_OF_CONDUCT.md`, `SUPPORT.md`,
  issue/PR templates, Dependabot configuration.
- CI workflow running the 12 console tests on Windows and Linux,
  plus a ruff lint job.

### Fixed

- README clone URL placeholder replaced with the real repository URL.
- Python version wording: 3.12+ (documented/tested on 3.12.3, core
  verified on 3.14.3) instead of an exact-version claim.
- Removed stale sibling-directory claim and empty screenshots section.
