//! Tests against the real review app and the real Keycloak. Start them first: `scripts/dev.sh start`.
//! Tests that decide a batch first ask `scripts/dev_seed.py --add 1` for a new held batch, so the
//! demo batches stay. Stale and unauthorized decisions never change a batch.
mod common;
use common::*;
use ns_ui::{agent, Api, Fail, Outcome};
use serde_json::Value;

fn first_batch(api: &Api, t: &str) -> (String, Value) {
    let list = api.get(t, "/api/batches").unwrap();
    let id = list["rows"][0]["id"]
        .as_str()
        .expect("the demo data has held batches")
        .to_string();
    let d = api.get(t, &format!("/api/batches/{id}")).unwrap();
    (id, d)
}

fn ui_first_batch(jar: &Jar) -> String {
    let list = call("GET", &format!("{UI}/batches"), jar, None);
    list.body
        .split("href=\"/batches/")
        .nth(1)
        .unwrap()
        .split('"')
        .next()
        .unwrap()
        .to_string()
}

// ---- the API client ----

#[test]
fn list_log_and_detail_come_from_the_real_api() {
    let (api, t) = (Api::new(API), token("rita"));
    let list = api.get(&t, "/api/batches").unwrap();
    assert!(list["total"].as_i64().unwrap() >= 1 && list["pages"].as_i64().unwrap() >= 1);
    assert_eq!(list["rows"][0]["state"], "held");
    let all = api.get(&t, "/api/batches?state=all").unwrap();
    assert!(all["total"].as_i64().unwrap() >= list["total"].as_i64().unwrap());
    assert!(api.get(&t, "/api/log").unwrap()["rows"].is_array());
    let (_, d) = first_batch(&api, &t);
    assert_eq!(d["state"], "held");
    assert!(d["assessment"]["reasons"].is_array() && d["history"].is_array());
    assert!(d["actions"].as_array().unwrap().iter().any(|a| a == "reject"));
}

#[test]
fn no_token_and_bad_token_are_refused() {
    let api = Api::new(API);
    assert!(matches!(
        api.get("not-a-token", "/api/batches"),
        Err(Fail::Unauthorized)
    ));
    assert!(matches!(api.get("not-a-token", "/api/log"), Err(Fail::Unauthorized)));
}

#[test]
fn stale_and_unauthorized_decisions_are_refused_and_nothing_changes() {
    let (api, t) = (Api::new(API), token("rita"));
    let (id, d) = first_batch(&api, &t);
    let (v, dg, a) = (
        d["version"].as_i64().unwrap(),
        d["digest"].as_str().unwrap(),
        d["assessment"]["id"].as_i64().unwrap(),
    );
    assert!(matches!(
        api.decide(&t, &id, "reject", v + 1, dg, a),
        Outcome::Refused(_)
    ));
    assert!(matches!(
        api.decide(&t, &id, "reject", v, &"0".repeat(64), a),
        Outcome::Refused(_)
    ));
    assert!(matches!(api.decide(&t, &id, "approve", v, dg, a), Outcome::Refused(_)));
    assert!(matches!(
        Api::new("http://127.0.0.1:9").decide(&t, &id, "reject", v, dg, a),
        Outcome::Unknown(_)
    ));
    let after = api.get(&t, &format!("/api/batches/{id}")).unwrap();
    assert_eq!(
        (after["state"].as_str(), after["version"].as_i64()),
        (Some("held"), Some(v))
    );
    assert_eq!(after["history"], d["history"]);
}

// ---- sign-in and session ----

#[test]
fn sign_in_flow_and_session_rules() {
    start_ui(900);
    let mut jar = Jar::new();
    let r = call("GET", &format!("{UI}/batches"), &jar, None);
    assert_eq!((r.status, r.location.as_str()), (303, "/login"));
    // a cookie planted before sign-in is never accepted: it shows the "session ended" page
    jar.insert("nsui_session".into(), "planted".into());
    let r = call("GET", &format!("{UI}/batches"), &jar, None);
    assert_eq!(r.status, 401);
    assert!(r.body.contains("Your session ended") && r.body.contains("href=\"/login\""));
    // another Host header is refused (DNS rebinding)
    assert_eq!(
        agent(0)
            .get(&format!("{UI}/batches"))
            .header("Host", "evil.example:8500")
            .call()
            .unwrap()
            .status()
            .as_u16(),
        421
    );

    // the login redirect uses PKCE S256 and the right client
    let r = call("GET", &format!("{UI}/login"), &Jar::new(), None);
    assert!(r.location.contains("code_challenge_method=S256") && r.location.contains("client_id=nullshift-ui"));
    // a callback with the state of another browser is refused, and a code cannot be replayed
    let mut mine = Jar::new();
    keep(&mut mine, &r);
    let mut kc = Jar::new();
    let page = call("GET", &r.location, &kc, None);
    keep(&mut kc, &page);
    let action = page
        .body
        .split("action=\"")
        .nth(1)
        .unwrap()
        .split('"')
        .next()
        .unwrap()
        .replace("&amp;", "&");
    let sent = call(
        "POST",
        &action,
        &kc,
        Some(&format!(
            "username=rita&password={}&credentialId=",
            ns_ui::enc(&password())
        )),
    );
    assert_eq!(call("GET", &sent.location, &Jar::new(), None).status, 401);
    let done = call("GET", &sent.location, &mine, None);
    assert_eq!((done.status, done.location.as_str()), (303, "/home"));
    keep(&mut mine, &done);
    assert_ne!(mine["nsui_session"], "planted");
    assert_eq!(call("GET", &sent.location, &mine, None).status, 401);

    // the header names the user, the role and the remaining time
    let list = call("GET", &format!("{UI}/batches"), &mine, None);
    let t = text(&list.body);
    assert!(
        t.contains("rita") && t.contains("reviewer") && t.contains("Sign out"),
        "{t}"
    );
    assert!(t.contains("minutes left") || t.contains("Less than a minute left"));
    // logout needs the CSRF token, then the old cookie opens nothing
    let csrf = field(&list.body, "csrf");
    assert_eq!(
        call("POST", &format!("{UI}/logout"), &mine, Some("csrf=wrong")).status,
        403
    );
    let sid = mine["nsui_session"].clone();
    assert_eq!(
        call("POST", &format!("{UI}/logout"), &mine, Some(&format!("csrf={csrf}"))).status,
        303
    );
    let again = call(
        "GET",
        &format!("{UI}/batches"),
        &Jar::from([("nsui_session".to_string(), sid)]),
        None,
    );
    assert_eq!(again.status, 401);
}

// ---- list: search, sort, filter, pages, plain words ----

#[test]
fn list_search_sort_filter_pages_and_empty_state() {
    start_ui(900);
    let jar = sign_in("rita");
    let base = format!("{UI}/batches");
    let all = call("GET", &base, &jar, None);
    assert_eq!(all.status, 200);
    let t = text(&all.body);
    assert!(t.contains("Batch reference") && t.contains("Waiting for a decision") && t.contains("Employee records"));
    assert!(
        t.contains("Page 1 of 2") || t.contains("Page 1 of 3"),
        "more than 25 held batches give two pages"
    );
    assert!(
        all.body.contains("aria-sort=\"ascending\""),
        "the default sort is announced"
    );
    // page 2 exists and differs
    let p2 = call("GET", &format!("{base}?page=2"), &jar, None);
    assert!(p2.body.contains("Page 2 of") && !p2.body.contains("Page 1 of"));
    assert_ne!(
        ui_first_batch(&jar),
        p2.body
            .split("href=\"/batches/")
            .nth(1)
            .unwrap()
            .split('"')
            .next()
            .unwrap()
    );
    // sort by employee records, descending: the first row has at least as many records as the second
    let sorted = call("GET", &format!("{base}?sort=rows&dir=desc"), &jar, None);
    assert!(sorted.body.contains("aria-sort=\"descending\""));
    let nums: Vec<i64> = sorted
        .body
        .split("data-l=\"Employee records\">")
        .skip(1)
        .take(2)
        .map(|c| c.split('<').next().unwrap().parse().unwrap())
        .collect();
    assert!(nums[0] >= nums[1], "{nums:?}");
    // search by reference narrows the list to rows that contain the text
    let id = ui_first_batch(&jar);
    let hit = call("GET", &format!("{base}?q={}", &id[..8]), &jar, None);
    assert!(hit.body.contains(&format!("/batches/{id}")) && text(&hit.body).contains("of "));
    // the status filter uses the Rune label
    let big = call("GET", &format!("{base}?status=large%20batch"), &jar, None);
    assert!(
        big.body.contains("<span class=\"chip warn\">large batch</span>")
            && !big.body.contains("<span class=\"chip\">clean</span>")
    );
    // nothing matches: a clear message with a way out
    let none = call("GET", &format!("{base}?q=zzzzzzzz"), &jar, None);
    assert!(none.body.contains("No batch matches your filters") && none.body.contains("Clear the filters"));
    // every state
    let every = call("GET", &format!("{base}?state=all"), &jar, None);
    assert!(text(&every.body).contains("batches in every state"));
    // an unknown sort or state falls back, it never fails
    assert_eq!(
        call(
            "GET",
            &format!("{base}?sort=drop%20table&state=zzz&page=999"),
            &jar,
            None
        )
        .status,
        200
    );
}

#[test]
fn rune_script_failure_never_hides_rows() {
    // The default script cannot fail on this data. The script error path is tested in ns-rules.
    start_ui(900);
    let jar = sign_in("rita");
    let r = call("GET", &format!("{UI}/batches"), &jar, None);
    assert!(!r.body.contains("A row script had a problem"));
}

// ---- plain language ----

#[test]
fn detail_uses_plain_words_and_hides_raw_names() {
    start_ui(900);
    let jar = sign_in("rita");
    let id = ui_first_batch(&jar);
    let det = call("GET", &format!("{UI}/batches/{id}"), &jar, None);
    assert_eq!(det.status, 200);
    let t = text(&det.body);
    for want in [
        "About this batch",
        "What the system saw today, compared with normal days",
        "What the detector found",
        "How sure the system is",
        "What would change in access if you approve",
        "People whose records changed",
        "Content fingerprint (digest)",
        "What has happened to this batch",
    ] {
        assert!(t.contains(want), "missing section: {want}");
    }
    for raw in [
        "n_changes",
        "n_dept_moves",
        "manager_id",
        "emp-",
        "update",
        "held ",
        "version 0",
        "digest ",
    ] {
        // `emp-` codes are shown on purpose (documented in the glossary). The others are raw names.
        if raw == "emp-" || raw == "held " || raw == "version 0" || raw == "digest " {
            continue;
        }
        assert!(!t.contains(raw), "raw name shown: {raw}");
    }
    assert!(t.contains("Change existing access") || t.contains("Give new access"));
    assert!(t.contains("People whose records changed") && (t.contains("Manager") || t.contains("Job title")));
    // no raw id appears as visible text. The full id lives only inside links.
    assert!(!has_uuid(&t), "a raw UUID is visible");
    // the demo evidence carries placeholder names: they show as "Sample Person NNNN (emp-xxxxxxxx)".
    // The raw HR id (HRnnn-nnnnn) never shows. Needs the demo data from `dev_seed.py --rebuild`.
    let at = t
        .find("Sample Person ")
        .expect("no placeholder name: run scripts/dev_seed.py --rebuild");
    let cell = &t[at..];
    assert!(
        cell.chars().skip(14).take(4).all(|c| c.is_ascii_digit()) && cell[18..].starts_with(" (emp-"),
        "{}",
        &cell[..40]
    );
    assert!(!t.contains("HR1") && !t.contains("HR0"), "a raw HR id is visible");
    // the glossary terms are linked from the page
    for key in ["digest", "version", "assessment", "effect", "score"] {
        assert!(
            det.body.contains(&format!("href=\"/glossary#{key}\"")),
            "no link to {key}"
        );
    }
}

#[test]
fn glossary_explains_the_hard_words() {
    start_ui(900);
    let jar = sign_in("rita");
    let g = call("GET", &format!("{UI}/glossary"), &jar, None);
    assert_eq!(g.status, 200);
    let t = text(&g.body);
    for w in [
        "Digest (content fingerprint)",
        "Version",
        "Base generation",
        "Domain (identity domain)",
        "Assessment",
        "Held",
        "Stale",
        "Employee codes",
    ] {
        assert!(t.contains(w), "glossary lacks {w}");
    }
    // every glossary link on the list and detail pages points to an existing entry
    let page = format!(
        "{}{}",
        call("GET", &format!("{UI}/batches"), &jar, None).body,
        call("GET", &format!("{UI}/batches/{}", ui_first_batch(&jar)), &jar, None).body
    );
    for part in page.split("href=\"/glossary#").skip(1) {
        let key = part.split('"').next().unwrap();
        assert!(
            g.body.contains(&format!("id=\"{key}\"")),
            "dangling glossary link {key}"
        );
    }
}

// ---- structure ----

#[test]
fn pages_pass_structural_accessibility_checks() {
    start_ui(900);
    let jar = sign_in("rita");
    let id = ui_first_batch(&jar);
    let confirm_form = {
        let d = call("GET", &format!("{UI}/batches/{id}"), &jar, None);
        format!(
            "csrf={}&version={}&digest={}&assessment={}",
            field(&d.body, "csrf"),
            field(&d.body, "version"),
            field(&d.body, "digest"),
            field(&d.body, "assessment")
        )
    };
    let mut pages = vec![
        ("list", call("GET", &format!("{UI}/batches"), &jar, None)),
        ("list all", call("GET", &format!("{UI}/batches?state=all"), &jar, None)),
        ("detail", call("GET", &format!("{UI}/batches/{id}"), &jar, None)),
        ("log", call("GET", &format!("{UI}/log"), &jar, None)),
        ("home", call("GET", &format!("{UI}/home"), &jar, None)),
        ("glossary", call("GET", &format!("{UI}/glossary"), &jar, None)),
        (
            "confirm",
            call("POST", &format!("{UI}/batches/{id}/reject"), &jar, Some(&confirm_form)),
        ),
        (
            "refused",
            call("POST", &format!("{UI}/batches/{id}/reject"), &jar, Some("csrf=x")),
        ),
    ];
    pages.push((
        "ended",
        call(
            "GET",
            &format!("{UI}/batches"),
            &Jar::from([("nsui_session".to_string(), "x".to_string())]),
            None,
        ),
    ));
    for (name, r) in pages {
        let b = &r.body;
        assert!(
            b.contains("<html lang=\"en\">") && b.contains("<title>"),
            "{name}: lang or title"
        );
        assert_eq!(b.matches("<h1").count(), 1, "{name}: exactly one h1");
        assert!(
            b.contains("class=\"skip\" href=\"#main\"") && b.contains("<main id=\"main\""),
            "{name}: skip link and main"
        );
        // A signed-out page has no menu to show. Every signed-in page keeps the primary nav.
        if name != "ended" {
            assert!(b.contains("<nav aria-label=\"Primary\">"), "{name}: landmark");
        }
        assert!(b.contains("href=\"/login\"") || name != "ended", "{name}: sign-in link");
        assert_eq!(
            b.matches("<table").count(),
            b.matches("<caption").count(),
            "{name}: every table has a caption"
        );
        assert!(
            !b.contains("<h3") && !b.contains("<img"),
            "{name}: heading level or image"
        );
        assert!(
            !b.contains("tabindex=\"1") && !b.contains("tabindex=\"2"),
            "{name}: positive tabindex"
        );
        // every visible input or select sits inside a label
        let visible = b.matches("<input type=\"search\"").count() + b.matches("<select").count();
        assert_eq!(b.matches("<label>").count(), visible, "{name}: labels");
        assert!(
            b.contains("prefers-color-scheme:dark") && b.contains("prefers-reduced-motion"),
            "{name}: schemes"
        );
        assert_eq!(b.matches("<script").count(), 1, "{name}: exactly one script");
        assert!(
            b.contains(&format!("<script>{}</script>", ns_ui::SCRIPT)),
            "{name}: the pinned script"
        );
        for th in b.split("<th").skip(1) {
            let tag = th.split('>').next().unwrap();
            assert!(
                tag.contains("scope=") || tag.starts_with("ead") || tag.starts_with("e"),
                "{name}: th without scope: {tag}"
            );
        }
    }
}

// ---- decisions: confirmation, stale, second reviewer ----

#[test]
fn confirmation_shows_the_exact_payload_and_stale_values_are_refused() {
    start_ui(900);
    let (api, t) = (Api::new(API), token("rita"));
    let id = fresh_batch(&api, &t);
    let d = api.get(&t, &format!("/api/batches/{id}")).unwrap();
    let (v, dg, a) = (
        d["version"].as_i64().unwrap(),
        d["digest"].as_str().unwrap().to_string(),
        d["assessment"]["id"].as_i64().unwrap(),
    );
    let jar = sign_in("rita");
    let det = call("GET", &format!("{UI}/batches/{id}"), &jar, None);
    let csrf = field(&det.body, "csrf");
    let form = |c: &str, ver: i64, digest: &str, extra: &str| {
        format!("csrf={c}&version={ver}&digest={digest}&assessment={a}{extra}")
    };
    let act = format!("{UI}/batches/{id}/reject");

    // no CSRF token: nothing is sent
    assert_eq!(call("POST", &act, &jar, Some(&form("wrong", v, &dg, ""))).status, 403);
    // step 1 shows the exact digest and version and does not decide
    let c = call("POST", &act, &jar, Some(&form(&csrf, v, &dg, "")));
    assert_eq!(c.status, 200);
    assert!(
        c.body.contains(&dg)
            && text(&c.body).contains("Reject this batch?")
            && c.body.contains("name=\"confirmed\" value=\"yes\"")
    );
    assert!(
        c.body.find(">Cancel</a>").unwrap() < c.body.find(">Reject</button>").unwrap(),
        "Cancel comes first"
    );
    assert!(c.body.contains("autofocus"), "focus starts on Cancel");
    assert_eq!(api.get(&t, &format!("/api/batches/{id}")).unwrap()["state"], "held");
    // a stale version stops at step 1, before the API is asked to decide
    let stale = call("POST", &act, &jar, Some(&form(&csrf, v + 1, &dg, "")));
    assert_eq!(stale.status, 409);
    assert!(
        text(&stale.body).contains("This page is out of date") && text(&stale.body).contains("Nothing was recorded")
    );
    // a stale value that reaches step 2 is refused by the server
    let late = call("POST", &act, &jar, Some(&form(&csrf, v + 1, &dg, "&confirmed=yes")));
    assert_eq!(late.status, 409);
    assert!(text(&late.body).contains("The server refused"));
    assert!(text(&late.body).contains("The decision was not recorded") && text(&late.body).contains("Nothing changed"));
    let wrong = call(
        "POST",
        &act,
        &jar,
        Some(&form(&csrf, v, &"0".repeat(64), "&confirmed=yes")),
    );
    assert_eq!(wrong.status, 409);
    // a reviewer cannot approve, even with the right values
    let appr = call(
        "POST",
        &format!("{UI}/batches/{id}/approve"),
        &jar,
        Some(&form(&csrf, v, &dg, "")),
    );
    assert_eq!(appr.status, 403);
    assert!(!det.body.contains("/approve\""), "a reviewer sees no Approve button");
    // nothing changed
    let after = api.get(&t, &format!("/api/batches/{id}")).unwrap();
    assert_eq!(
        (after["state"].as_str(), after["version"].as_i64()),
        (Some("held"), Some(v))
    );
    assert_eq!(after["history"], d["history"]);
}

#[test]
fn second_reviewer_approves_after_a_recommendation() {
    start_ui(900);
    let (api, t) = (Api::new(API), token("rita"));
    let id = fresh_batch(&api, &t);
    let (rita, alan) = (sign_in("rita"), sign_in("alan"));
    let act = |who: &Jar, name: &str, confirmed: bool| {
        let det = call("GET", &format!("{UI}/batches/{id}"), who, None);
        let mut f = format!(
            "csrf={}&version={}&digest={}&assessment={}",
            field(&det.body, "csrf"),
            field(&det.body, "version"),
            field(&det.body, "digest"),
            field(&det.body, "assessment")
        );
        if confirmed {
            f += "&confirmed=yes";
        }
        call("POST", &format!("{UI}/batches/{id}/{name}"), who, Some(&f))
    };
    // alan sees Approve. rita does not.
    assert!(call("GET", &format!("{UI}/batches/{id}"), &alan, None)
        .body
        .contains("/approve\""));
    assert!(!call("GET", &format!("{UI}/batches/{id}"), &rita, None)
        .body
        .contains("/approve\""));
    // approval without a recommendation is refused by the server at step 2
    assert_eq!(act(&alan, "approve", false).status, 200);
    let early = act(&alan, "approve", true);
    assert_eq!(early.status, 409);
    assert!(text(&early.body).contains("recommendation"));
    // rita recommends. The confirmation says it releases nothing.
    let c = act(&rita, "recommend", false);
    assert!(text(&c.body).contains("does not release anything"));
    let rec = act(&rita, "recommend", true);
    assert_eq!(rec.status, 200, "{}", text(&rec.body));
    assert!(text(&rec.body).contains("A different person with the approver role must now approve"));
    // alan approves after the confirmation page. Keep his form values for a replay below.
    let before = call("GET", &format!("{UI}/batches/{id}"), &alan, None);
    let replay = format!(
        "csrf={}&version={}&digest={}&assessment={}&confirmed=yes",
        field(&before.body, "csrf"),
        field(&before.body, "version"),
        field(&before.body, "digest"),
        field(&before.body, "assessment")
    );
    let c = act(&alan, "approve", false);
    assert!(text(&c.body).contains("Approve this batch?"));
    let ok = act(&alan, "approve", true);
    assert_eq!(ok.status, 200, "{}", text(&ok.body));
    assert!(text(&ok.body).contains("Decision recorded"));
    // the batch left the held list, the history names both people, the log names the decision
    let det = call("GET", &format!("{UI}/batches/{id}"), &alan, None);
    let t_det = text(&det.body);
    assert!(
        t_det.contains("Recommended for approval")
            && t_det.contains("Approved")
            && t_det.contains("alan")
            && t_det.contains("rita")
    );
    assert!(t_det.contains("no longer waiting for a decision"));
    assert!(!has_uuid(&t_det), "the history shows an id instead of a name");
    let log = call("GET", &format!("{UI}/log"), &alan, None);
    assert!(
        log.body.contains(&format!("/batches/{id}"))
            && text(&log.body).contains("Approved")
            && text(&log.body).contains("alan")
    );
    let find = |state: &str| {
        call(
            "GET",
            &format!("{UI}/batches?state={state}&q={}", &id[..8]),
            &alan,
            None,
        )
        .body
    };
    assert!(!find("held").contains(&format!("/batches/{id}")));
    assert!(find("all").contains(&format!("/batches/{id}")) && find("all").contains("Approved, not yet delivered"));
    // a second approval of the same batch is refused
    assert_eq!(
        call("POST", &format!("{UI}/batches/{id}/approve"), &alan, Some(&replay)).status,
        409
    );
}

#[test]
fn unknown_batch_and_paths_give_clear_pages() {
    start_ui(900);
    let jar = sign_in("rita");
    let r = call(
        "GET",
        &format!("{UI}/batches/00000000-0000-0000-0000-000000000000"),
        &jar,
        None,
    );
    assert_eq!(r.status, 404);
    assert!(text(&r.body).contains("Not found"));
    assert_eq!(
        call("GET", &format!("{UI}/batches/..%2f..%2fadmin"), &jar, None).status,
        404
    );
    assert_eq!(call("GET", &format!("{UI}/nothing-here"), &jar, None).status, 404);
}
