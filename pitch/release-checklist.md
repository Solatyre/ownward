# Ownward — release handoff

## Prepared

- Ownward product branding across the application, backend display strings, deck and documentation.
- Judge-facing README and clean screenshot gallery in `docs/screenshots/`.
- Devpost story: `pitch/devpost.md`.
- Tagline, GitHub description, video description and suggested commit message: `pitch/submission-copy.md`.
- Three-minute demo and cue card: `pitch/demo-plan.md`, `pitch/demo-cue-card.md`.

## Verification — 29 November 2026

- Full regression command passed: 4 static/MCP tests, 55 API contracts, 5 provider mocks and 25/25 browser demo steps, including 8/8 evals.
- Seven-slide deck passed 14 layout checks across 1280×720 and 1440×900.
- Settings regression passed 16 theme/state combinations, contrast checks, keyboard dismissal, enlarged text and motion preferences.
- Git whitespace check passed. No `.env`, SQLite database or `auth.json` is tracked. Credential-pattern matches were confined to named test fixtures; this is a basic local check, not a full repository-history security audit.
- Existing environment names, preference keys, checkout path and MCP integration identifiers remain compatible with earlier installations.

## Remaining publishing steps

1. Review the final diff and create the release commit. Changes have not been committed or pushed by this preparation pass.
2. Push to the existing repository, or rename the repository on GitHub and update the remote first. Current remote: `https://github.com/Solatyre/vivaprep-ai.git`.
3. Add actual team members and contributions on Devpost.
4. Record/upload the demo and add its real URL. A video has not been created by this documentation pass.
5. Add the final repository URL and choose the event's actual Reply category.
6. Submit on Devpost. No public deployment or Devpost submission has been made.

The product is a formative prototype. Test passes do not establish educational effectiveness, misconduct detection, or a complete accessibility certification.
