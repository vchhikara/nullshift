//! Tests that need no stack. The UI runs for real on a free port. A stub plays two servers: the
//! identity provider (token endpoint) and the review service (`/api`, `/healthz`). The stub keeps
//! a list of every decision it receives, so a test can prove that a refused request sent nothing.
//!
//! These tests cover: health routes, Host check, security headers, cookie flags (with and without
//! the secure setting), sign-in state and PKCE, replay, session fixation, CSRF, logout, malformed
//! requests, oversize bodies, and the in-flight cap. The stub is a test double, not the real
//! services: the real ones are covered by `live.rs`.
use base64::{engine::general_purpose::URL_SAFE_NO_PAD as B64, Engine};
use ns_ui::{agent, Config};
use std::net::TcpListener;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

const ID: &str = "11111111-2222-3333-4444-555555555555";

struct Stub {
    port: u16,
    up: Arc<AtomicBool>,
    slow_ms: Arc<AtomicU64>,
    decisions: Arc<Mutex<Vec<String>>>,
    token: String,
}

fn free_port() -> u16 {
    TcpListener::bind("127.0.0.1:0").unwrap().local_addr().unwrap().port()
}

fn fake_token(roles: &[&str]) -> String {
    let h = B64.encode(r#"{"alg":"RS256"}"#);
    let p =
        B64.encode(serde_json::json!({"preferred_username": "tester", "realm_access": {"roles": roles}}).to_string());
    format!("{h}.{p}.c2ln")
}

fn stub() -> Stub {
    let port = free_port();
    let s = tiny_http::Server::http(("127.0.0.1", port)).unwrap();
    let st = Stub {
        port,
        up: Arc::new(AtomicBool::new(true)),
        slow_ms: Arc::new(AtomicU64::new(0)),
        decisions: Arc::new(Mutex::new(vec![])),
        token: fake_token(&["reviewer"]),
    };
    let (up, slow, dec, tok) = (
        st.up.clone(),
        st.slow_ms.clone(),
        st.decisions.clone(),
        st.token.clone(),
    );
    std::thread::spawn(move || {
        for mut req in s.incoming_requests() {
            let (up, slow, dec, tok) = (up.clone(), slow.clone(), dec.clone(), tok.clone());
            std::thread::spawn(move || {
                let mut body = String::new();
                {
                    use std::io::Read;
                    let _ = req.as_reader().take(1 << 16).read_to_string(&mut body);
                }
                let url = req.url().to_string();
                let path = url.split('?').next().unwrap().to_string();
                let auth = req
                    .headers()
                    .iter()
                    .find(|h| h.field.as_str().as_str().eq_ignore_ascii_case("authorization"))
                    .map(|h| h.value.as_str().to_string())
                    .unwrap_or_default();
                let json = |code: u16, v: serde_json::Value| {
                    tiny_http::Response::from_string(v.to_string()).with_status_code(code)
                };
                let method = req.method().to_string();
                let resp = if path.ends_with("/openid-connect/token") {
                    if body.contains("code=bad") {
                        json(400, serde_json::json!({"error": "invalid_grant"}))
                    } else {
                        json(200, serde_json::json!({"access_token": tok, "expires_in": 300}))
                    }
                } else if path == "/healthz" {
                    if up.load(Ordering::SeqCst) {
                        tiny_http::Response::from_string("ok").with_status_code(200)
                    } else {
                        tiny_http::Response::from_string("down").with_status_code(503)
                    }
                } else if auth != format!("Bearer {tok}") {
                    json(401, serde_json::json!({"detail": "invalid token"}))
                } else if method == "POST" {
                    dec.lock().unwrap().push(format!("{path} {body}"));
                    json(200, serde_json::json!({"ok": true}))
                } else {
                    std::thread::sleep(Duration::from_millis(slow.load(Ordering::SeqCst)));
                    if path == "/api/batches" {
                        json(
                            200,
                            serde_json::json!({"page": 1, "pages": 1, "total": 1, "rows": [
                            {"id": ID, "version": 0, "state": "held", "sealed": "2026-12-04 01:00:00", "rows": 5, "blocking": 0}]}),
                        )
                    } else if path == format!("/api/batches/{ID}") {
                        json(
                            200,
                            serde_json::json!({"id": ID, "state": "held", "version": 0, "digest": "d".repeat(64),
                            "page": 1, "assessment": null, "actions": [], "history": []}),
                        )
                    } else if path == "/api/log" {
                        json(200, serde_json::json!({"page": 1, "pages": 1, "total": 0, "rows": []}))
                    } else {
                        json(404, serde_json::json!({"detail": "no"}))
                    }
                };
                let _ = req.respond(resp);
            });
        }
    });
    st
}

struct Ui {
    base: String,
    port: u16,
    server: Arc<tiny_http::Server>,
    stub: Stub,
}

impl Drop for Ui {
    fn drop(&mut self) {
        self.server.unblock();
    }
}

fn ui(secure: bool, max_conn: usize) -> Ui {
    ui_with(secure, max_conn, 900)
}

fn ui_with(secure: bool, max_conn: usize, max_session_secs: u64) -> Ui {
    let stub = stub();
    let port = free_port();
    let cfg = Config {
        host: "127.0.0.1".into(),
        port,
        api: format!("http://127.0.0.1:{}", stub.port),
        realm: format!("http://127.0.0.1:{}/realms/nullshift", stub.port),
        rules: None,
        max_session_secs,
        secure,
        max_conn,
    };
    let server = ns_ui::start(cfg).expect("free port");
    Ui {
        base: format!("http://127.0.0.1:{port}"),
        port,
        server,
        stub,
    }
}

struct R {
    status: u16,
    headers: Vec<(String, String)>,
    body: String,
}

impl R {
    fn h(&self, n: &str) -> String {
        self.headers
            .iter()
            .filter(|(k, _)| k.eq_ignore_ascii_case(n))
            .map(|(_, v)| v.clone())
            .collect::<Vec<_>>()
            .join(" | ")
    }
    fn cookies(&self) -> Vec<String> {
        self.headers
            .iter()
            .filter(|(k, _)| k.eq_ignore_ascii_case("set-cookie"))
            .map(|(_, v)| v.clone())
            .collect()
    }
}

fn send(method: &str, url: &str, cookie: &str, host: Option<&str>, body: Option<&str>) -> R {
    let a = agent(0);
    let r = if matches!(method, "POST" | "PUT" | "DELETE") {
        let mut req = match method {
            "POST" => a.post(url),
            "PUT" => a.put(url),
            _ => a.delete(url).force_send_body(),
        };
        if !cookie.is_empty() {
            req = req.header("Cookie", cookie);
        }
        if let Some(h) = host {
            req = req.header("Host", h);
        }
        req.header("Content-Type", "application/x-www-form-urlencoded")
            .send(body.unwrap_or(""))
    } else {
        let mut req = a.get(url);
        if !cookie.is_empty() {
            req = req.header("Cookie", cookie);
        }
        if let Some(h) = host {
            req = req.header("Host", h);
        }
        req.call()
    };
    let mut r = r.unwrap_or_else(|e| panic!("{method} {url}: {e}"));
    let headers = r
        .headers()
        .iter()
        .map(|(k, v)| (k.to_string(), v.to_str().unwrap_or("").to_string()))
        .collect();
    R {
        status: r.status().as_u16(),
        headers,
        body: r.body_mut().read_to_string().unwrap_or_default(),
    }
}

fn get(u: &Ui, path: &str, cookie: &str) -> R {
    send("GET", &format!("{}{path}", u.base), cookie, None, None)
}

fn post(u: &Ui, path: &str, cookie: &str, body: &str) -> R {
    send("POST", &format!("{}{path}", u.base), cookie, None, Some(body))
}

/// Value of a named cookie from the Set-Cookie lines of a reply.
fn set_cookie(r: &R, name: &str) -> Option<String> {
    r.cookies().iter().find(|c| c.starts_with(&format!("{name}="))).cloned()
}

fn value(line: &str) -> String {
    line.split(';').next().unwrap().split_once('=').unwrap().1.to_string()
}

fn query(loc: &str, key: &str) -> String {
    loc.split('?')
        .nth(1)
        .unwrap_or("")
        .split('&')
        .find_map(|p| p.strip_prefix(&format!("{key}=")))
        .unwrap_or("")
        .to_string()
}

/// Sign in through the stub identity provider. Returns the session cookie header value.
fn sign_in(u: &Ui) -> String {
    let r = get(u, "/login", "");
    assert_eq!(r.status, 303);
    let state = query(&r.h("location"), "state");
    let login_cookie = value(&set_cookie(&r, "nsui_login").unwrap());
    let cb = get(
        u,
        &format!("/callback?code=good&state={state}"),
        &format!("nsui_login={login_cookie}"),
    );
    assert_eq!((cb.status, cb.h("location").as_str()), (303, "/home"), "{}", cb.body);
    format!(
        "nsui_session={}",
        value(&set_cookie(&cb, "nsui_session").expect("a session cookie"))
    )
}

const HEADERS: [&str; 5] = [
    "cache-control",
    "x-content-type-options",
    "referrer-policy",
    "content-security-policy",
    "x-frame-options",
];

// ---- health ----

#[test]
fn health_is_up_and_ready_follows_the_review_service() {
    let u = ui(false, 64);
    let h = get(&u, "/healthz", "");
    assert_eq!((h.status, h.body.as_str()), (200, "ok\n"));
    assert_eq!(get(&u, "/readyz", "").status, 200);
    u.stub.up.store(false, Ordering::SeqCst);
    let r = get(&u, "/readyz", "");
    assert_eq!(r.status, 503);
    assert!(r.body.contains("not ready"));
    assert_eq!(
        get(&u, "/healthz", "").status,
        200,
        "liveness does not depend on the service"
    );
}

// ---- headers, host, request id ----

#[test]
fn every_answer_has_the_security_headers_and_a_request_id() {
    let u = ui(false, 64);
    let session = sign_in(&u);
    let mut ids = std::collections::HashSet::new();
    for (path, cookie) in [
        ("/healthz", ""),
        ("/signed-out", ""),
        ("/login", ""),
        ("/batches", ""),
        ("/batches", "nsui_session=planted"),
        ("/batches", session.as_str()),
        ("/nothing", session.as_str()),
        ("/batches/not-a-uuid", session.as_str()),
        ("/home", session.as_str()),
    ] {
        let r = get(&u, path, cookie);
        for h in HEADERS {
            assert!(!r.h(h).is_empty(), "{path} lacks {h}");
        }
        assert_eq!(r.h("cache-control"), "no-store");
        assert!(r.h("content-security-policy").contains("default-src 'none'"));
        // One fixed script is allowed and pinned by its hash. Nothing else may run.
        let csp = r.h("content-security-policy");
        assert!(
            csp.contains(&format!("script-src {};", ns_ui::script_hash())),
            "the CSP pins the one script: {csp}"
        );
        assert!(
            !csp.contains("script-src 'unsafe") && !csp.contains("'unsafe-eval'"),
            "{csp}"
        );
        if r.body.starts_with("<!doctype") {
            assert_eq!(r.body.matches("<script").count(), 1, "{path}: exactly one script");
            assert!(
                r.body.contains(&format!("<script>{}</script>", ns_ui::SCRIPT)),
                "{path}"
            );
        } else {
            assert!(!r.body.contains("<script"), "{path}: a plain answer has no script");
        }
        assert!(
            !r.body.contains(" onclick=") && !r.body.contains("javascript:"),
            "{path}: no inline handler"
        );
        assert!(ids.insert(r.h("x-request-id")), "request ids repeat");
        assert!(r.h("strict-transport-security").is_empty(), "no HSTS over plain http");
    }
}

#[test]
fn a_wrong_host_header_gets_421_on_every_route() {
    let u = ui(false, 64);
    for host in [
        "evil.test",
        "127.0.0.1",
        "127.0.0.1:1",
        &format!("evil.test:{}", u.port),
        "",
    ] {
        let r = send("GET", &format!("{}/batches", u.base), "", Some(host), None);
        assert_eq!(r.status, 421, "Host {host:?}");
        assert!(!r.body.contains("batch"), "nothing is shown");
    }
    assert_eq!(
        send(
            "GET",
            &format!("{}/healthz", u.base),
            "",
            Some(&format!("localhost:{}", u.port)),
            None
        )
        .status,
        200,
        "localhost is the one other name in loopback mode"
    );
}

#[test]
fn hsts_and_the_secure_flag_follow_the_setting() {
    for secure in [false, true] {
        let u = ui(secure, 64);
        let r = get(&u, "/login", "");
        let c = set_cookie(&r, "nsui_login").unwrap();
        assert!(
            c.contains("HttpOnly") && c.contains("SameSite=Lax") && c.contains("Max-Age=300"),
            "{c}"
        );
        assert_eq!(c.contains("Secure"), secure, "{c}");
        let s = sign_in(&u);
        assert!(s.starts_with("nsui_session="));
        assert_eq!(!r.h("strict-transport-security").is_empty(), secure);
        let again = get(&u, "/login", "");
        let _ = again;
    }
}

// ---- sign-in ----

#[test]
fn the_sign_in_redirect_has_pkce_state_and_an_exact_redirect_uri() {
    let u = ui(false, 64);
    let r = get(&u, "/login", "");
    let loc = r.h("location");
    assert!(loc.contains("/protocol/openid-connect/auth?"), "{loc}");
    assert_eq!(query(&loc, "response_type"), "code");
    assert_eq!(query(&loc, "code_challenge_method"), "S256");
    assert_eq!(query(&loc, "client_id"), "nullshift-ui");
    assert_eq!(
        query(&loc, "code_challenge").len(),
        43,
        "SHA-256 in base64url without padding"
    );
    assert_eq!(
        query(&loc, "redirect_uri"),
        ns_ui::enc(&format!("http://127.0.0.1:{}/callback", u.port))
    );
    let (s1, s2) = (query(&loc, "state"), query(&query_of(&get(&u, "/login", "")), "state"));
    assert!(s1.len() >= 40 && s1 != s2, "state is long and new every time");
    assert_eq!(
        value(&set_cookie(&r, "nsui_login").unwrap()),
        s1,
        "the cookie binds the state to this browser"
    );
}

fn query_of(r: &R) -> String {
    r.h("location")
}

#[test]
fn a_bad_callback_never_opens_a_session() {
    let u = ui(false, 64);
    let r = get(&u, "/login", "");
    let state = query(&r.h("location"), "state");
    let mine = format!("nsui_login={}", value(&set_cookie(&r, "nsui_login").unwrap()));
    let cases = [
        ("no code or state", "/callback".to_string(), String::new()),
        ("no state", "/callback?code=good".to_string(), mine.clone()),
        ("no cookie", format!("/callback?code=good&state={state}"), String::new()),
        (
            "another browser's state",
            format!("/callback?code=good&state={state}"),
            "nsui_login=other".to_string(),
        ),
        (
            "wrong state",
            "/callback?code=good&state=forged".to_string(),
            mine.clone(),
        ),
        (
            "provider refuses the code",
            format!("/callback?code=bad&state={state}"),
            mine.clone(),
        ),
    ];
    for (name, path, cookie) in cases {
        let c = get(&u, &path, &cookie);
        assert_eq!(c.status, 401, "{name}");
        assert!(set_cookie(&c, "nsui_session").is_none(), "{name}: no session");
    }
    // the state was spent by the refused code: a valid code with it is now refused too
    let again = get(&u, &format!("/callback?code=good&state={state}"), &mine);
    assert_eq!(again.status, 401, "a state is used once");
}

#[test]
fn a_used_callback_cannot_be_replayed() {
    let u = ui(false, 64);
    let r = get(&u, "/login", "");
    let state = query(&r.h("location"), "state");
    let jar = format!("nsui_login={}", value(&set_cookie(&r, "nsui_login").unwrap()));
    assert_eq!(get(&u, &format!("/callback?code=good&state={state}"), &jar).status, 303);
    assert_eq!(get(&u, &format!("/callback?code=good&state={state}"), &jar).status, 401);
}

#[test]
fn a_planted_session_cookie_is_never_accepted_and_sign_in_makes_a_new_one() {
    let u = ui(false, 64);
    let planted = "nsui_session=attacker-chosen-value";
    let before = get(&u, "/batches", planted);
    assert_eq!(before.status, 401);
    // sign in while the planted cookie is in the browser
    let r = get(&u, "/login", planted);
    let state = query(&r.h("location"), "state");
    let jar = format!(
        "{planted}; nsui_login={}",
        value(&set_cookie(&r, "nsui_login").unwrap())
    );
    let cb = get(&u, &format!("/callback?code=good&state={state}"), &jar);
    let fresh = value(&set_cookie(&cb, "nsui_session").unwrap());
    assert_ne!(fresh, "attacker-chosen-value");
    assert!(fresh.len() >= 40);
    assert_eq!(
        get(&u, "/batches", planted).status,
        401,
        "the planted value still opens nothing"
    );
    assert_eq!(get(&u, "/batches", &format!("nsui_session={fresh}")).status, 200);
}

#[test]
fn the_session_cookie_is_locked_down() {
    for secure in [false, true] {
        let u = ui(secure, 64);
        let r = get(&u, "/login", "");
        let state = query(&r.h("location"), "state");
        let jar = format!("nsui_login={}", value(&set_cookie(&r, "nsui_login").unwrap()));
        let cb = get(&u, &format!("/callback?code=good&state={state}"), &jar);
        let c = set_cookie(&cb, "nsui_session").unwrap();
        assert!(
            c.contains("HttpOnly") && c.contains("SameSite=Lax") && c.contains("Path=/"),
            "{c}"
        );
        assert!(
            c.contains("Max-Age=300"),
            "the token life (300) is shorter than the cap (900): {c}"
        );
        assert_eq!(c.contains("Secure"), secure, "{c}");
    }
}

// ---- CSRF and logout ----

#[test]
fn a_decision_without_the_right_csrf_token_reaches_nobody() {
    let u = ui(false, 64);
    let s = sign_in(&u);
    let body = format!("version=0&digest={}&assessment=1&confirmed=yes", "d".repeat(64));
    for (name, extra) in [
        ("missing", String::new()),
        ("wrong", "&csrf=nope".to_string()),
        ("empty", "&csrf=".to_string()),
        ("other length", format!("&csrf={}", "a".repeat(500))),
    ] {
        for action in ["recommend", "approve", "reject"] {
            let r = post(&u, &format!("/batches/{ID}/{action}"), &s, &format!("{body}{extra}"));
            assert_eq!(r.status, 403, "{name} {action}");
            assert!(r.body.contains("CSRF"));
        }
    }
    assert!(u.stub.decisions.lock().unwrap().is_empty(), "no decision was sent");
}

#[test]
fn a_post_without_a_session_goes_to_sign_in_and_sends_nothing() {
    let u = ui(false, 64);
    let r = post(
        &u,
        &format!("/batches/{ID}/reject"),
        "",
        "version=0&digest=d&assessment=1&csrf=x",
    );
    assert_eq!((r.status, r.h("location").as_str()), (303, "/login"));
    let r = post(&u, &format!("/batches/{ID}/reject"), "nsui_session=planted", "csrf=x");
    assert_eq!(r.status, 401);
    assert!(u.stub.decisions.lock().unwrap().is_empty());
}

#[test]
fn logout_needs_the_csrf_token_and_ends_the_session() {
    let u = ui(false, 64);
    let s = sign_in(&u);
    assert_eq!(post(&u, "/logout", &s, "").status, 403);
    assert_eq!(post(&u, "/logout", &s, "csrf=wrong").status, 403);
    assert_eq!(
        get(&u, "/batches", &s).status,
        200,
        "a refused logout leaves the session alone"
    );
    let page = get(&u, "/batches", &s).body;
    let csrf = page
        .split("name=\"csrf\" value=\"")
        .nth(1)
        .unwrap()
        .split('"')
        .next()
        .unwrap()
        .to_string();
    let out = post(&u, "/logout", &s, &format!("csrf={}", ns_ui::enc(&csrf)));
    assert_eq!(out.status, 303);
    assert!(out.h("location").contains("/protocol/openid-connect/logout?"));
    assert!(out.h("set-cookie").contains("Max-Age=0"));
    assert_eq!(get(&u, "/batches", &s).status, 401, "the old cookie opens nothing");
}

// ---- malformed requests ----

#[test]
fn odd_paths_and_queries_never_break_the_server() {
    let u = ui(false, 64);
    let s = sign_in(&u);
    let long = "a".repeat(5000);
    let paths = vec![
        "/batches/not-a-uuid".to_string(),
        "/batches/%00".to_string(),
        format!("/batches/{ID}/approve"),
        format!("/batches/{ID}?page=-5"),
        format!("/batches/{ID}?page=abc"),
        format!("/batches/{ID}?page=99999999999999999999"),
        "/batches?page=0".into(),
        "/batches?page=99999999999999999999".into(),
        "/batches?sort=%27;--&dir=desc&state=all&status=%ff&q=%25%zz".into(),
        format!("/batches?q={long}"),
        "/batches?q=%00%01".into(),
        "/batches/../../etc/passwd".into(),
        "//batches".into(),
        "/%2e%2e/%2e%2e/etc/passwd".into(),
        "/log?page=-1".into(),
        "/glossary#x".into(),
    ];
    for p in paths {
        let r = get(&u, &p, &s);
        assert!(matches!(r.status, 200 | 303 | 404 | 405), "{p}: {}", r.status);
        assert!(!r.body.contains("panicked"), "{p}");
    }
    for m in ["PUT", "DELETE"] {
        let r = send(m, &format!("{}/batches", u.base), &s, None, Some(""));
        assert!(matches!(r.status, 404 | 405), "{m}: {}", r.status);
    }
    assert_eq!(get(&u, "/healthz", "").status, 200, "still alive");
}

#[test]
fn a_huge_body_is_cut_and_refused() {
    let u = ui(false, 64);
    let s = sign_in(&u);
    let big = format!("version=0&digest={}", "A".repeat(2_000_000));
    let r = post(&u, &format!("/batches/{ID}/approve"), &s, &big);
    assert_eq!(r.status, 403, "the body is cut at 64 KiB, so the CSRF field is missing");
    assert!(u.stub.decisions.lock().unwrap().is_empty());
    assert_eq!(get(&u, "/healthz", "").status, 200);
}

#[test]
fn a_page_never_shows_markup_from_a_hostile_value() {
    let u = ui(false, 64);
    let s = sign_in(&u);
    let r = get(
        &u,
        "/batches?q=%3Cscript%3Ealert(1)%3C/script%3E&status=%22%3E%3Cimg%20src=x%3E",
        &s,
    );
    assert_eq!(r.status, 200);
    assert!(!r.body.contains("<script>alert"), "the query is escaped");
    assert!(!r.body.contains("<img src=x>"));
}

// ---- load ----

#[test]
fn the_in_flight_cap_answers_503_and_recovers() {
    let u = ui(false, 2);
    let s = sign_in(&u);
    u.stub.slow_ms.store(700, Ordering::SeqCst);
    let url = format!("{}/batches", u.base);
    let hs: Vec<_> = (0..8)
        .map(|_| {
            let (url, s) = (url.clone(), s.clone());
            std::thread::spawn(move || send("GET", &url, &s, None, None).status)
        })
        .collect();
    let codes: Vec<u16> = hs.into_iter().map(|h| h.join().unwrap()).collect();
    assert!(codes.contains(&503), "some were shed: {codes:?}");
    assert!(codes.contains(&200), "some were served: {codes:?}");
    assert!(codes.iter().all(|c| *c == 200 || *c == 503), "{codes:?}");
    u.stub.slow_ms.store(0, Ordering::SeqCst);
    std::thread::sleep(Duration::from_millis(900));
    assert_eq!(get(&u, "/batches", &s).status, 200, "recovered");
}

#[test]
fn an_unreachable_review_service_shows_a_plain_message_and_no_secret() {
    let u = ui(false, 64);
    let s = sign_in(&u);
    let dead = free_port();
    // a second UI whose API port is closed, with the same sign-in stub
    let cfg = Config {
        host: "127.0.0.1".into(),
        port: free_port(),
        api: format!("http://127.0.0.1:{dead}"),
        realm: format!("http://127.0.0.1:{}/realms/nullshift", u.stub.port),
        rules: None,
        max_session_secs: 900,
        secure: false,
        max_conn: 64,
    };
    let port = cfg.port;
    let server = ns_ui::start(cfg).unwrap();
    let u2 = Ui {
        base: format!("http://127.0.0.1:{port}"),
        port,
        server,
        stub: stub(),
    };
    let jar = sign_in(&u2);
    let r = get(&u2, "/batches", &jar);
    assert_eq!(r.status, 502);
    assert!(r.body.contains("not reachable"));
    assert!(r.body.contains("Nothing changed"));
    assert!(!r.body.contains(&u.stub.token), "the token is never printed");
    let _ = s;
}

#[test]
fn a_session_never_outlives_the_cap_even_when_the_token_lives_longer() {
    // The stub identity provider says the token lives 300 seconds. The cap is 2 seconds.
    let u = ui_with(false, 64, 2);
    let c = sign_in(&u);
    assert_eq!(get(&u, "/batches", &c).status, 200);
    std::thread::sleep(std::time::Duration::from_secs(3));
    let r = get(&u, "/batches", &c);
    assert_eq!(r.status, 401, "an ended session is refused");
    assert!(r.body.contains("Your session ended"), "the page says so");
    assert!(r.h("set-cookie").contains("Max-Age=0"), "the cookie is cleared");
}

#[test]
fn the_account_page_needs_a_session_and_shows_the_two_person_rule() {
    let u = ui(false, 64);
    let r = get(&u, "/account", "");
    assert_eq!(r.status, 303, "no session goes to sign in");
    let s = sign_in(&u);
    let r = get(&u, "/account", &s);
    assert_eq!(r.status, 200);
    for text in [
        "A different person with the approver role must approve",
        "released only after two different people decide",
        "Open the glossary",
    ] {
        assert!(r.body.contains(text), "{text}");
    }
    assert!(r.body.contains("action=\"/logout\""), "sign out form");
}

#[test]
fn the_menu_shows_the_held_count_and_the_log_shows_approved_and_rejected() {
    let u = ui(false, 64);
    let s = sign_in(&u);
    let r = get(&u, "/account", &s);
    assert!(
        r.body.contains("class=\"badge\" aria-label=\"1 waiting\""),
        "held count in the menu"
    );
    let r = get(&u, "/log", &s);
    for t in ["Decisions taken", "Approved", "Rejected"] {
        assert!(r.body.contains(&format!("<span>{t}</span>")), "{t}");
    }
}
