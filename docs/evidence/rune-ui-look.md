# Rune UI: what was seen (2026-12-04, second pass)

Run: `scripts/dev.sh start`, then `ui-rs/target/release/ns-ui` on 127.0.0.1:8500. Browser: a built-in browser. Users: `rita` (reviewer) and `alan` (approver) from the real Keycloak. The browser cookie came from a curl sign-in (Obscura blocks localhost), so the sign-in itself is covered by `ns-ui/tests/live.rs`, not by this look. Screenshots are scaled previews of the viewport in `docs/evidence/rune-ui/`. The files `list.jpg`, `detail.jpg` and `stale-refusal.jpg` show the first version of the UI (before this pass).

## Light mode (emulated `prefers-color-scheme: light`, 1100x800)
- `light-list.jpg`: the batch list, with the filter bar, state chips and sort arrow. A flaw seen here: the sealed time wrapped over two lines. Fixed with a no-wrap cell.
- `light-decision-log.jpg`: the decision log (when, decision, who, batch reference, version, start of the fingerprint).
- `light-session-ended.jpg`: an unknown or ended cookie gives "Your session ended" with a Sign in button, HTTP 401.

## Narrow window (375x812 mobile preset)
- First measure: the list page was 395 px wide in a 375 px window. The search field did not shrink. Fixed in `style.css` (fields use the full width below 640 px). After the fix: scrollWidth 375 of 375 on the list, detail, log and glossary pages.
- `mobile-light-list.jpg`, `mobile-light-detail.jpg`, `mobile-dark-decision.jpg`: filters stack, tables scroll sideways inside a labelled region, decision buttons are 44 px high (read with JavaScript: 44, 44).
- A second flaw seen: the sticky header took about a sixth of the phone screen. It is static below 640 px now (not looked at again after that change; only the CSS rule was added).

## Keyboard only (real Tab and Enter key presses, no mouse)
Focus order from the page start on the list: Skip link, Batches, Decision log, Glossary, Sign out, the links in the lead text, the search field, the two selects, the Apply button, then the table column titles and rows.
- Recommend by `rita`: Tab x6 to "Skip to the decision", Enter, Tab to "Recommend approval…", Enter, Tab to "Cancel and go back" then "Yes, recommend approval", Enter. Result page "Decision recorded" (`light-recommend-recorded.jpg`).
- Approve by `alan` on the same batch: same keys, "Approve…", confirmation page, "Yes, approve" with a visible focus ring (`light-confirm-approve-keyboard-focus.jpg`), Enter. Result: "Approval recorded". The decision log lists it.
- Reject by `alan` on a second new batch: same keys, "Reject…", "Yes, reject", Enter. Result: "Rejection recorded".
- Enter on "Cancel and go back" returned to the batch and recorded nothing.
- Flaw found and fixed: the first Tab stop in the decision section was a glossary link, so a quick Enter left the page. The links are removed from the decision text and from the payload labels on the confirmation page.
- `autofocus` is set on Cancel, but this browser did not apply it (focus stayed on the page body). Cancel comes before the confirm button in the tab order, so the first decision control a keyboard reaches is Cancel.

## Second reviewer
`rita` recommended, `alan` approved: both by keyboard (above) and by `second_reviewer_approves_after_a_recommendation` in `live.rs`. The history names both people. A flaw found by that test: the history showed rita's raw subject id. The API now adds the reviewer name (`who`, from a new `by` field in the audit detail) and the UI never shows an id-like actor.

## Contrast (computed by `theme.rs` test `every_text_pair_reaches_wcag_aa`, WCAG 2.x ratios)
Light: text on page 15.5, on card 16.8, muted 6.4 and 6.9, link 6.2 and 6.8, white on button 5.6, white on approve 5.4, reject text 6.7, chips 6.5 to 7.5.
Dark: text 19.3 and 15.6, muted 8.2 and 6.6, link 9.6 and 7.8, white on button 5.1, white on approve 5.4, reject text 8.4, chips 7.9 to 9.0.
The test failed once: the dark approve button was 4.41. The colour was changed. All pairs are at least 4.5, the focus ring pair at least 3.

## Not verified
Real screen readers (no NVDA, VoiceOver or Orca run). Windows high-contrast mode. Browsers other than the the tool built-in one (a Chromium build). Printing (a print style exists, not looked at). Zoom to 200 percent and text-only zoom. A phone with a real touch screen (a 375 px emulation only). The `title` tooltips on glossary terms do not show for keyboard users, the linked glossary page is the keyboard route. Light mode on mobile was seen for list and detail only.

## Placeholder names (2026-12-04, 1100 px wide, light)

Run: `uv run python scripts/dev_seed.py --rebuild`, `scripts/dev.sh start --ui`, signed in as `alan` through a curl sign-in. Headless Chromium took the shots, cropped to the changed region. The sign-in password does not appear in any image. Text was read first: the people tables show "Sample Person NNNN (emp-xxxxxxxx)" and no raw HR id.
- `names-list.png` (copy `docs/board/img/list.png`): the held-batch list. The list shows batch references only, so no names appear here.
- `names-detail-people.png` (copy `docs/board/img/detail-people.png`): the table "People whose records changed". Each row shows the placeholder name and the code. The note above the table says that demo data may add a name.
- `names-approve.png` (copy `docs/board/img/approve.png`): the approve confirmation with the exact version and digest. Cancel has the focus.
- The names are invented and belong to nobody. A real feed shows codes only.
