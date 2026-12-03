# Rune UI: what was seen (2026-12-04)

Run: `scripts/dev.sh start`, then `ui-rs/target/release/ns-ui` on 127.0.0.1:8500. Browser: a built-in browser at 1100x800, dark scheme (system setting). Sign-in used Keycloak (user `rita`, reviewer). The browser session cookie was set from a curl sign-in, because Obscura blocks localhost. The sign-in itself, with the real Keycloak page, is covered by `ns-ui/tests/live.rs`.

Seen (screenshots in `docs/evidence/rune-ui/`, scaled previews of the viewport, not pixel-cropped):

- `list.jpg`: 29 held batches, 25 per page, pager "Page 1 of 2". The Status chip comes from the Rune script: "clean" up to 1000 rows, "large batch" above. The filter box is present.
- `detail.jpg`: summary (state, version, digest), observed against history, reasons, uncertainty, impact counts, effects, changed identities, decision buttons "Recommend" and "Reject" (reviewer role: no Approve). Employee ids show as `emp-xxxxxxxx` pseudonyms from the API.
- `stale-refusal.jpg`: the Reject form with its hidden version changed to 1 (batch is at 0). The server answered 409. The page says "stale: batch is not held at that version. Nothing changed."

Mistake found during the run: my first tamper edited the Recommend form, not the Reject form. The Reject then carried the correct version and the server recorded a real reject for demo batch `63b65b2a`. This is dev seed data (`scripts/dev_seed.py` rebuilds it). The second try edited the right form and was refused.

Not seen: light mode, mobile width, keyboard-only use, screen reader. Not checked: an approve by `alan` through the UI. Observed text came from `get_page_text`. Visual quality is my reading of the screenshots only.
