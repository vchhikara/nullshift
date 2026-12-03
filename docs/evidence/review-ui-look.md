# Review screen look (2026-12-03)

Tool: built-in browser pane. Target: `src/nullshift/review/app.py` served on 127.0.0.1 over the demo data (`scripts/dev_seed.py`). Method: text first, then crops, one full-frame look at the end. Label: observed.

Sign-in: the real app at 8400 sent the browser to the real Keycloak page ("Sign in to your account", PKCE parameters in the URL). I did not read the test password, so I did not sign in there. For the screens below I ran a throwaway copy of the same app with a local fake provider (scratch file, not in git). The login code, cookies and CSRF fields are the real code. The real Keycloak code flow is covered by `tests/sre/test_browser_keycloak.py`.

Seen and fixed:
- The "Skip to main content" link showed on every page. It is now hidden until it gets keyboard focus.
- The decision buttons sat at the bottom, below two long tables. I added a "Go to the decision" link in the summary.
- The pages had no style. I added a small inline style sheet: spacing, table borders, focus outline, green approve button, red reject button.

Seen and left:
- The History table is empty for a new batch and shows only its header.
- Effects and changed identities share one page number, so both tables move together.
- Approve by a person without a prior recommendation from another person showed "Decision refused ... Nothing changed" with status 409. This is the intended refusal.

Not done: no human usability study, no WCAG audit, only one browser, one screen width, no dark mode check. Logout was exercised in tests, not in the harness (the harness signs in again at once).
