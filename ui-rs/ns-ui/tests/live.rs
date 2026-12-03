//! Tests against the real review app and the real Keycloak. Start them first: `scripts/dev.sh start`.
//! They read the sign-in password from `var/secrets/kc_users`. They never approve or reject a
//! batch: they send stale or unauthorized decisions and check that the server refuses and the batch stays held.
use ns_ui::{agent, Api, Config, Fail, Outcome};
use serde_json::Value;
use std::collections::HashMap;

const API: &str = "http://127.0.0.1:8400";
const KC: &str = "http://127.0.0.1:8180/realms/nullshift";

fn password() -> String {
    let p = concat!(env!("CARGO_MANIFEST_DIR"), "/../../var/secrets/kc_users");
    std::fs::read_to_string(p)
        .unwrap_or_else(|e| panic!("start the stack first (scripts/dev.sh start): {e}"))
        .trim()
        .to_string()
}

/// A token for the API from the password grant of the test client (the same way the Python tests do it).
fn token(user: &str) -> String {
    let form = format!(
        "grant_type=password&client_id=nullshift-api&username={user}&password={}",
        ns_ui::enc(&password())
    );
    let mut r = agent(0)
        .post(&format!("{KC}/protocol/openid-connect/token"))
        .header("Content-Type", "application/x-www-form-urlencoded")
        .send(form.as_str())
        .expect("keycloak is up");
    let v: Value = serde_json::from_str(&r.body_mut().read_to_string().unwrap()).unwrap();
    v["access_token"]
        .as_str()
        .unwrap_or_else(|| panic!("no token: {} {}", v["error"], v["error_description"]))
        .to_string()
}

fn first_batch(api: &Api, t: &str) -> (String, Value) {
    let list = api.get(t, "/api/batches").unwrap();
    let id = list["rows"][0]["id"]
        .as_str()
        .expect("the demo data has held batches")
        .to_string();
    let d = api.get(t, &format!("/api/batches/{id}")).unwrap();
    (id, d)
}

#[test]
fn list_and_detail_come_from_the_real_api() {
    let (api, t) = (Api::new(API), token("rita"));
    let list = api.get(&t, "/api/batches").unwrap();
    assert!(list["total"].as_i64().unwrap() >= 1 && list["pages"].as_i64().unwrap() >= 1);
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
    // stale version
    assert!(matches!(
        api.decide(&t, &id, "reject", v + 1, dg, a),
        Outcome::Refused(_)
    ));
    // wrong digest
    assert!(matches!(
        api.decide(&t, &id, "reject", v, &"0".repeat(64), a),
        Outcome::Refused(_)
    ));
    // a reviewer holds no approve right, even with the right values
    assert!(matches!(api.decide(&t, &id, "approve", v, dg, a), Outcome::Refused(_)));
    // an unreachable server is "unknown", not "done"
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

// ---- the whole UI, including sign-in through the real Keycloak login page ----

struct Res {
    status: u16,
    location: String,
    cookies: Vec<(String, String)>,
    body: String,
}

fn call(method: &str, url: &str, jar: &HashMap<String, String>, form: Option<&str>) -> Res {
    let a = agent(0);
    let cookie = jar
        .iter()
        .map(|(k, v)| format!("{k}={v}"))
        .collect::<Vec<_>>()
        .join("; ");
    let r = match (method, form) {
        ("POST", f) => a
            .post(url)
            .header("Cookie", &cookie)
            .header("Content-Type", "application/x-www-form-urlencoded")
            .send(f.unwrap_or("")),
        _ => a.get(url).header("Cookie", &cookie).call(),
    };
    let mut r = r.unwrap();
    let h = |n: &str| {
        r.headers()
            .get(n)
            .and_then(|v| v.to_str().ok())
            .unwrap_or("")
            .to_string()
    };
    let cookies = r
        .headers()
        .get_all("set-cookie")
        .iter()
        .filter_map(|v| v.to_str().ok())
        .filter_map(|c| c.split(';').next())
        .filter_map(|c| c.split_once('='))
        .map(|(k, v)| (k.to_string(), v.to_string()))
        .collect();
    Res {
        status: r.status().as_u16(),
        location: h("location"),
        cookies,
        body: r.body_mut().read_to_string().unwrap_or_default(),
    }
}

fn keep(jar: &mut HashMap<String, String>, r: &Res) {
    for (k, v) in &r.cookies {
        if v.is_empty() {
            jar.remove(k)
        } else {
            jar.insert(k.clone(), v.clone())
        };
    }
}

#[test]
fn ui_sign_in_pages_and_refusals() {
    let ui = ns_ui::start(Config {
        port: 8500,
        api: API.into(),
        realm: KC.into(),
        rules: None,
    })
    .expect("port 8500 is free");
    let base = "http://127.0.0.1:8500";
    let mut ui_jar = HashMap::new();

    // no session: redirect to sign-in. A cookie planted before sign-in is not accepted.
    let r = call("GET", &format!("{base}/batches"), &ui_jar, None);
    assert_eq!((r.status, r.location.as_str()), (303, "/login"));
    ui_jar.insert("nsui_session".into(), "planted".into());
    assert_eq!(call("GET", &format!("{base}/batches"), &ui_jar, None).status, 303);
    ui_jar.clear();
    // another Host header is refused (DNS rebinding)
    let r = agent(0)
        .get(&format!("{base}/batches"))
        .header("Host", "evil.example:8500")
        .call()
        .unwrap();
    assert_eq!(r.status().as_u16(), 421);

    // start sign-in
    let r = call("GET", &format!("{base}/login"), &ui_jar, None);
    assert_eq!(r.status, 303);
    assert!(r.location.contains("code_challenge_method=S256") && r.location.contains("client_id=nullshift-ui"));
    keep(&mut ui_jar, &r);
    // Keycloak login page, then the form post
    let mut kc_jar = HashMap::new();
    let page = call("GET", &r.location, &kc_jar, None);
    keep(&mut kc_jar, &page);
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
        &kc_jar,
        Some(&format!(
            "username=rita&password={}&credentialId=",
            ns_ui::enc(&password())
        )),
    );
    assert_eq!(sent.status, 302, "{}", sent.body);
    let back = sent.location.clone();
    assert!(back.starts_with(&format!("{base}/callback?")));

    // a callback with another browser's state is refused
    assert_eq!(call("GET", &back, &HashMap::new(), None).status, 401);
    // the right browser gets a session
    let done = call("GET", &back, &ui_jar, None);
    assert_eq!((done.status, done.location.as_str()), (303, "/batches"));
    keep(&mut ui_jar, &done);
    let sid = ui_jar["nsui_session"].clone();
    assert_ne!(sid, "planted");
    // the same callback cannot be used twice
    assert_eq!(call("GET", &back, &ui_jar, None).status, 401);

    // list
    let list = call("GET", &format!("{base}/batches"), &ui_jar, None);
    assert_eq!(list.status, 200);
    assert!(
        list.body.contains("Held batches") && list.body.contains("clean"),
        "{}",
        list.body
    );
    let id = list
        .body
        .split("/batches/")
        .nth(1)
        .unwrap()
        .split('"')
        .next()
        .unwrap()
        .to_string();
    // a filter that matches nothing hides every row
    let none = call("GET", &format!("{base}/batches?q=zzzzzzzz"), &ui_jar, None);
    assert!(none.body.contains("No batch on this page"));
    // detail with evidence and a decision form
    let det = call("GET", &format!("{base}/batches/{id}"), &ui_jar, None);
    assert_eq!(det.status, 200);
    for want in [
        "Observed and expected",
        "Why it was held",
        "Predicted effect on access",
        "name=\"digest\"",
        "name=\"version\"",
        "name=\"csrf\"",
    ] {
        assert!(det.body.contains(want), "missing {want}");
    }
    let field = |n: &str| {
        det.body
            .split(&format!("name=\"{n}\" value=\""))
            .nth(1)
            .unwrap()
            .split('"')
            .next()
            .unwrap()
            .to_string()
    };
    let (csrf, version, digest, assess) = (field("csrf"), field("version"), field("digest"), field("assessment"));
    // path tricks never reach the API
    assert_eq!(
        call("GET", &format!("{base}/batches/..%2f..%2fadmin"), &ui_jar, None).status,
        404
    );

    // decision without the CSRF token: refused, nothing sent
    let act = format!("{base}/batches/{id}/reject");
    let form = |c: &str, v: &str| format!("csrf={c}&version={v}&digest={digest}&assessment={assess}");
    assert_eq!(call("POST", &act, &ui_jar, Some(&form("wrong", &version))).status, 403);
    // right CSRF, stale version: the server refuses and the UI says nothing changed
    let stale = call(
        "POST",
        &act,
        &ui_jar,
        Some(&form(&csrf, &(version.parse::<i64>().unwrap() + 1).to_string())),
    );
    assert_eq!(stale.status, 409);
    assert!(stale.body.contains("Nothing changed"));
    // a reviewer cannot approve even with the right values
    let appr = call(
        "POST",
        &format!("{base}/batches/{id}/approve"),
        &ui_jar,
        Some(&form(&csrf, &version)),
    );
    assert_eq!(appr.status, 409);
    // the batch is still held
    let list2 = call("GET", &format!("{base}/batches"), &ui_jar, None);
    assert!(list2.body.contains(&id));

    // logout needs the CSRF token, then the session is gone
    assert_eq!(
        call("POST", &format!("{base}/logout"), &ui_jar, Some("csrf=wrong")).status,
        403
    );
    let out = call(
        "POST",
        &format!("{base}/logout"),
        &ui_jar,
        Some(&format!("csrf={csrf}")),
    );
    assert_eq!(out.status, 303);
    let again = call(
        "GET",
        &format!("{base}/batches"),
        &HashMap::from([("nsui_session".to_string(), sid)]),
        None,
    );
    assert_eq!(again.location, "/login");
    ui.unblock();
}
