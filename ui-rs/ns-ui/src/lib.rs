//! Rust review UI (ADR-0014). One process. Listens on 127.0.0.1, or on one private LAN address when asked.
//!
//! Sign-in: OIDC code flow with PKCE (client `nullshift-ui`). The access token stays in this
//! process. The browser holds an opaque cookie and a CSRF token. Decisions go to the review
//! app's `/api` with the values the page showed. Any error means "nothing changed", never a release.
mod api;
mod labels;
mod pages;
mod theme;

pub use api::{agent, Api, Fail, Outcome};
use base64::{engine::general_purpose::URL_SAFE_NO_PAD as B64, Engine};
use ns_rules::Rules;
pub use pages::{script_hash, SCRIPT};
use sha2::{Digest, Sha256};
use std::collections::HashMap;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};
use tiny_http::{Header, Method, Request, Response, Server};

const SESSION: &str = "nsui_session";
const LOGIN: &str = "nsui_login";
const CLIENT: &str = "nullshift-ui";
const MAX_PAGES: i64 = 40;

#[derive(Clone)]
pub struct Config {
    /// The one address to listen on and to put into redirect URIs: 127.0.0.1, or one RFC1918 address (LAN mode).
    pub host: String,
    pub port: u16,
    pub api: String,
    pub realm: String,
    pub rules: Option<String>,
    /// Longest session in seconds. The token expiry can shorten it.
    pub max_session_secs: u64,
    /// True when browsers reach this UI over https (a TLS proxy in front). Adds Secure and HSTS.
    pub secure: bool,
    /// Most requests handled at once. More get 503 at once, so a flood cannot exhaust threads.
    pub max_conn: usize,
}

impl Config {
    pub fn from_env() -> Result<Config, String> {
        let e = |k: &str, d: &str| std::env::var(k).unwrap_or_else(|_| d.to_string());
        let kc = e("NS_KC_URL", "http://127.0.0.1:8180");
        let host = e("NS_LAN_IP", "127.0.0.1"); // LAN mode is opt-in: only NS_LAN_IP leaves loopback
        check_host(&host)?;
        Ok(Config {
            host,
            port: e("NS_UI_PORT", "8500").parse().unwrap_or(8500),
            api: e("NS_UI_API", "http://127.0.0.1:8400"),
            realm: format!("{}/realms/nullshift", kc.trim_end_matches('/')),
            rules: std::env::var("NS_UI_RULES").ok(),
            max_session_secs: 900,
            secure: e("NS_UI_SECURE", "0") == "1",
            max_conn: e("NS_UI_MAX_CONN", "64").parse().unwrap_or(64).clamp(1, 4096),
        })
    }
}

/// Accept loopback, or exactly one RFC1918 IPv4 address. Refuse any-address, tailscale (100.64/10), public and names.
pub fn check_host(h: &str) -> Result<(), String> {
    match h.parse::<std::net::Ipv4Addr>() {
        Ok(ip) if ip.octets() == [127, 0, 0, 1] || ip.is_private() => Ok(()),
        _ => Err(format!(
            "{h} is not 127.0.0.1 or a private LAN address (10/8, 172.16/12, 192.168/16)"
        )),
    }
}

struct Sess {
    token: String,
    name: String,
    roles: String,
    csrf: String,
    until: Instant,
}

/// What the cookie of a request means.
enum Auth {
    /// No cookie at all.
    Anonymous,
    /// A cookie that is unknown or ended. A planted cookie lands here too.
    Ended,
    Active {
        token: String,
        name: String,
        roles: String,
        csrf: String,
        minutes: u64,
    },
}

struct App {
    cfg: Config,
    api: Api,
    http: ureq::Agent,
    rules: Result<Rules, String>,
    sessions: Mutex<HashMap<String, Sess>>,
    logins: Mutex<HashMap<String, (String, Instant)>>,
}

/// Drop sessions that have ended, so they never pile up in memory.
fn purge(m: &mut HashMap<String, Sess>) {
    m.retain(|_, x| x.until > Instant::now());
}

/// Percent-encode everything except unreserved characters.
pub fn enc(s: &str) -> String {
    s.bytes().fold(String::new(), |mut o, b| {
        if b.is_ascii_alphanumeric() || b"-._~".contains(&b) {
            o.push(b as char)
        } else {
            o.push_str(&format!("%{b:02X}"))
        }
        o
    })
}

fn dec(s: &str) -> String {
    let b = s.replace('+', " ").into_bytes();
    let mut o = Vec::with_capacity(b.len());
    let mut k = 0;
    while k < b.len() {
        let hex = (b[k] == b'%' && k + 2 < b.len())
            .then(|| {
                std::str::from_utf8(&b[k + 1..k + 3])
                    .ok()
                    .and_then(|h| u8::from_str_radix(h, 16).ok())
            })
            .flatten();
        match hex {
            Some(v) => {
                o.push(v);
                k += 3
            }
            None => {
                o.push(b[k]);
                k += 1
            }
        }
    }
    String::from_utf8_lossy(&o).into_owned()
}

fn pairs(s: &str) -> HashMap<String, String> {
    s.split('&')
        .filter_map(|p| p.split_once('='))
        .map(|(k, v)| (dec(k), dec(v)))
        .collect()
}

fn random() -> String {
    let mut b = [0u8; 32];
    getrandom::fill(&mut b).expect("system random source");
    B64.encode(b)
}

/// Compare in constant time for equal lengths.
fn same(a: &str, b: &str) -> bool {
    a.len() == b.len() && a.bytes().zip(b.bytes()).fold(0, |d, (x, y)| d | (x ^ y)) == 0
}

fn is_uuid(s: &str) -> bool {
    s.len() == 36 && s.bytes().all(|c| c.is_ascii_hexdigit() || c == b'-')
}

struct Reply {
    status: u16,
    body: String,
    headers: Vec<(String, String)>,
}

impl Reply {
    fn html(status: u16, body: String) -> Reply {
        Reply {
            status,
            body,
            headers: vec![("Content-Type".into(), "text/html; charset=utf-8".into())],
        }
    }
    fn text(status: u16, body: &str) -> Reply {
        Reply {
            status,
            body: body.into(),
            headers: vec![("Content-Type".into(), "text/plain; charset=utf-8".into())],
        }
    }
    fn go(to: &str) -> Reply {
        Reply {
            status: 303,
            body: String::new(),
            headers: vec![("Location".into(), to.into())],
        }
    }
    fn with(mut self, k: &str, v: String) -> Reply {
        self.headers.push((k.into(), v));
        self
    }
}

fn cookie(name: &str, value: &str, age: u64, secure: bool) -> String {
    let s = if secure { "; Secure" } else { "" };
    format!("{name}={value}; Max-Age={age}; Path=/; HttpOnly; SameSite=Lax{s}")
}

fn sorry(status: u16, title: &str, text: &str) -> Reply {
    Reply::html(
        status,
        pages::page(
            title,
            &format!("<div class=\"note\" role=\"alert\"><p>{}</p></div>", pages::esc(text)),
            "",
            None,
        ),
    )
}

fn btn(href: &str, label: &str) -> String {
    format!(
        "<a class=\"btn\" href=\"{}\">{}</a>",
        pages::esc(href),
        pages::esc(label)
    )
}

impl App {
    fn session(&self, jar: &str) -> Auth {
        let Some(id) = cookie_value(jar, SESSION) else {
            return Auth::Anonymous;
        };
        let mut m = self.sessions.lock().unwrap();
        match m.get(&id) {
            Some(s) if s.until > Instant::now() => Auth::Active {
                token: s.token.clone(),
                name: s.name.clone(),
                roles: s.roles.clone(),
                csrf: s.csrf.clone(),
                minutes: (s.until - Instant::now()).as_secs().div_ceil(60),
            },
            _ => {
                m.remove(&id);
                Auth::Ended
            }
        }
    }

    fn login(&self) -> Reply {
        let (verifier, state) = (random(), random());
        let challenge = B64.encode(Sha256::digest(verifier.as_bytes()));
        let mut l = self.logins.lock().unwrap();
        l.retain(|_, (_, t)| t.elapsed() < Duration::from_secs(300));
        l.insert(state.clone(), (verifier, Instant::now()));
        let url = format!(
            "{}/protocol/openid-connect/auth?response_type=code&client_id={CLIENT}&redirect_uri={}&scope=openid&state={state}&code_challenge={challenge}&code_challenge_method=S256",
            self.cfg.realm,
            enc(&self.redirect())
        );
        Reply::go(&url).with("Set-Cookie", cookie(LOGIN, &state, 300, self.cfg.secure))
    }

    fn redirect(&self) -> String {
        format!("http://{}:{}/callback", self.cfg.host, self.cfg.port)
    }

    fn callback(&self, q: &HashMap<String, String>, jar: &str) -> Reply {
        let clear = format!("{LOGIN}=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax");
        let fail = |why: &str| {
            sorry(401, "Sign in failed", &format!("{why}. Open /login to try again.")).with("Set-Cookie", clear.clone())
        };
        let (Some(code), Some(state)) = (q.get("code"), q.get("state")) else {
            return fail("The provider sent no code");
        };
        // The state must match the cookie of this browser and be unused (one time).
        if cookie_value(jar, LOGIN).as_deref() != Some(state.as_str()) {
            return fail("The sign-in does not belong to this browser");
        }
        let Some((verifier, _)) = self.logins.lock().unwrap().remove(state) else {
            return fail("This sign-in is unknown or was already used");
        };
        let form = format!(
            "grant_type=authorization_code&code={}&client_id={CLIENT}&redirect_uri={}&code_verifier={}",
            enc(code),
            enc(&self.redirect()),
            enc(&verifier)
        );
        let r = self
            .http
            .post(&format!("{}/protocol/openid-connect/token", self.cfg.realm))
            .header("Content-Type", "application/x-www-form-urlencoded")
            .send(form.as_str());
        let (st, text) = match r {
            Ok(mut r) => (r.status().as_u16(), r.body_mut().read_to_string().unwrap_or_default()),
            Err(e) => return fail(&format!("The provider is not reachable ({e})")),
        };
        let v: serde_json::Value = serde_json::from_str(&text).unwrap_or_default();
        let (Some(token), 200) = (v["access_token"].as_str(), st) else {
            return fail("The provider refused the code");
        };
        let life = v["expires_in"].as_u64().unwrap_or(60).min(self.cfg.max_session_secs);
        // A new id at every sign-in: an id planted before sign-in is never accepted.
        let id = random();
        let s = Sess {
            token: token.into(),
            name: claim_name(token),
            roles: claim_roles(token),
            csrf: random(),
            until: Instant::now() + Duration::from_secs(life),
        };
        {
            let mut m = self.sessions.lock().unwrap();
            purge(&mut m);
            m.insert(id.clone(), s);
        }
        Reply::go("/home")
            .with("Set-Cookie", clear)
            .with("Set-Cookie", cookie(SESSION, &id, life, self.cfg.secure))
    }

    fn logout(&self, jar: &str, form: &HashMap<String, String>) -> Reply {
        let Some(id) = cookie_value(jar, SESSION) else {
            return Reply::go("/login");
        };
        let mut m = self.sessions.lock().unwrap();
        let Some(s) = m.get(&id) else {
            return Reply::go("/login");
        };
        if !same(form.get("csrf").map(String::as_str).unwrap_or(""), &s.csrf) {
            return sorry(403, "Refused", "The CSRF token is missing or wrong. Nothing changed.");
        }
        m.remove(&id);
        let back = enc(&format!("http://{}:{}/signed-out", self.cfg.host, self.cfg.port));
        Reply::go(&format!(
            "{}/protocol/openid-connect/logout?client_id={CLIENT}&post_logout_redirect_uri={back}",
            self.cfg.realm
        ))
        .with(
            "Set-Cookie",
            format!("{SESSION}=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax"),
        )
    }

    /// Load every page of the list (25 rows each) up to `MAX_PAGES`. The API pages, the UI filters.
    fn load_all(&self, token: &str, state: &str) -> Result<(Vec<serde_json::Value>, Option<i64>), Fail> {
        let mut rows = vec![];
        let mut total = None;
        for p in 1..=MAX_PAGES {
            let d = self.api.get(token, &format!("/api/batches?state={state}&page={p}"))?;
            total = d["total"].as_i64();
            rows.extend(d["rows"].as_array().cloned().unwrap_or_default());
            if p >= d["pages"].as_i64().unwrap_or(1) {
                return Ok((rows, None));
            }
        }
        // The service reports the true total, so the page can state it.
        Ok((rows, Some(total.unwrap_or(-1))))
    }

    /// Apply the Rune scripts to loaded rows. A failing script never hides rows.
    fn rows(&self, all: &[serde_json::Value], q: &str) -> (Vec<pages::Row>, String) {
        let mut note = String::new();
        let mut out = vec![];
        for r in all {
            let id = r["id"].as_str().unwrap_or("").to_string();
            let (v, n, b) = (
                r["version"].as_i64().unwrap_or(0),
                r["rows"].as_i64().unwrap_or(0),
                r["blocking"].as_i64().unwrap_or(0),
            );
            let (keep, label) = match &self.rules {
                Ok(rules) => (
                    rules.keep(&id, q).unwrap_or_else(|e| {
                        note = format!("The row filter script failed ({e}). All rows are shown.");
                        true
                    }),
                    rules.label(v, n, b).unwrap_or_else(|e| {
                        note = format!("The row label script failed ({e}).");
                        "no label".into()
                    }),
                ),
                Err(e) => {
                    note = format!("The row script did not compile ({e}). All rows are shown.");
                    (true, "no label".into())
                }
            };
            if keep {
                out.push(pages::Row {
                    id,
                    version: v,
                    state: r["state"].as_str().unwrap_or("held").into(),
                    sealed: r["sealed"].as_str().unwrap_or("").into(),
                    rows: n,
                    blocking: b,
                    label,
                });
            }
        }
        (out, note)
    }

    fn route(&self, method: &Method, url: &str, jar: &str, body: &str) -> Reply {
        let (path, query) = url.split_once('?').unwrap_or((url, ""));
        let q = pairs(query);
        let page_no = q.get("page").and_then(|p| p.parse::<i64>().ok()).unwrap_or(1).max(1);
        match (method, path) {
            (Method::Get, "/") => return Reply::go("/home"),
            // Liveness: this process answers. Readiness: the review service behind it answers too.
            (Method::Get, "/healthz") => return Reply::text(200, "ok\n"),
            (Method::Get, "/readyz") => {
                return match self.api.get_plain("/healthz") {
                    Ok(()) => Reply::text(200, "ready\n"),
                    Err(e) => Reply::text(503, &format!("not ready: {e}\n")),
                }
            }
            (Method::Get, "/login") => return self.login(),
            (Method::Get, "/callback") => return self.callback(&q, jar),
            (Method::Post, "/logout") => return self.logout(jar, &pairs(body)),
            (Method::Get, "/signed-out") => {
                return Reply::html(
                    200,
                    pages::page_bare(
                        "Signed out",
                        &pages::notice("good", "Signed out", &btn("/login", "Sign in again")),
                        "",
                        None,
                    ),
                )
            }
            _ => {}
        }
        let (token, name, roles, csrf, minutes) = match self.session(jar) {
            Auth::Anonymous => return Reply::go("/login"),
            Auth::Ended => {
                return Reply::html(
                    401,
                    pages::page_bare(
                        "Your session ended",
                        &pages::notice_d(
                            "stop",
                            "Your session ended",
                            "Sessions last at most 15 minutes. Nothing was changed by this page. Decisions you confirmed are saved.",
                            &btn("/login", "Sign in again"),
                        ),
                        "",
                        None,
                    ),
                )
                .with(
                    "Set-Cookie",
                    format!("{SESSION}=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax"),
                );
            }
            Auth::Active {
                token,
                name,
                roles,
                csrf,
                minutes,
            } => (token, name, roles, csrf, minutes),
        };
        let held = if *method == Method::Get && !matches!(path, "/healthz" | "/readyz") {
            self.api
                .get(&token, "/api/batches?state=held&page=1")
                .ok()
                .and_then(|d| d["total"].as_i64())
        } else {
            None
        };
        let me = pages::Me {
            name: &name,
            roles: &roles,
            csrf: &csrf,
            minutes,
            held,
        };
        let wrap = |status: u16, title: &str, active: &str, html: String| {
            Reply::html(status, pages::page(title, &html, active, Some(&me)))
        };
        // A page whose body brings its own heading (message cards and Home).
        let bare = |status: u16, title: &str, active: &str, html: String| {
            Reply::html(status, pages::page_bare(title, &html, active, Some(&me)))
        };
        let fail = |f: Fail| {
            match f {
            Fail::Unauthorized => Reply::html(
                401,
                pages::page_bare(
                    "Your session ended",
                    &pages::notice_d(
                            "stop",
                            "Your session ended",
                            "Sessions last at most 15 minutes. Nothing was changed by this page. Decisions you confirmed are saved.",
                            &btn("/login", "Sign in again"),
                        ),
                    "",
                    None,
                ),
            )
            .with(
                "Set-Cookie",
                format!("{SESSION}=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax"),
            ),
            Fail::Other(404, _) => bare(
                404,
                "Not found",
                "batches",
                pages::notice_d("", "Not found", "This batch does not exist, or it is outside your domains.", &btn("/batches", "Back to the batches")),
            ),
            Fail::Other(c, t) => bare(
                502,
                "The review service refused",
                "batches",
                pages::notice_d(
                    "stop",
                    &format!("The review service answered {c}: {t}"),
                    "Nothing changed.",
                    &btn("", "Try again"),
                ),
            ),
            Fail::Down(_) => bare(
                502,
                "The review service is not reachable",
                "batches",
                pages::notice_d(
                    "stop",
                    "The review service is not reachable",
                    "Nothing changed.",
                    &btn("", "Try again"),
                ),
            ),
        }
        };
        let parts: Vec<&str> = path.trim_matches('/').split('/').collect();
        match (method, parts.as_slice()) {
            (Method::Get, ["account"]) => wrap(200, "Account and help", "account", pages::account(&me)),
            (Method::Get, ["glossary"]) => wrap(200, "Glossary", "glossary", pages::glossary()),
            (Method::Get, ["home"]) => {
                let total = |r: Result<serde_json::Value, Fail>| r.ok().map(|d| (d["total"].as_i64(), d));
                let held = total(self.api.get(&token, "/api/batches?state=held&page=1"));
                let log = total(self.api.get(&token, "/api/log?page=1"));
                let recent = log
                    .as_ref()
                    .and_then(|(_, d)| d["rows"].as_array().cloned())
                    .unwrap_or_default();
                bare(
                    200,
                    "Home",
                    "home",
                    pages::home(&me, held.and_then(|h| h.0), log.and_then(|l| l.0), &recent),
                )
            }
            (Method::Get, ["log"]) => match self.api.get(&token, &format!("/api/log?page={page_no}")) {
                Err(f) => fail(f),
                Ok(d) => wrap(200, "Decision log", "log", pages::log(&d)),
            },
            (Method::Get, ["batches"]) => {
                let state = if q.get("state").map(String::as_str) == Some("all") {
                    "all"
                } else {
                    "held"
                };
                match self.load_all(&token, state) {
                    Err(f) => fail(f),
                    Ok((all, capped)) => {
                        let lq = pages::ListQ {
                            q: q.get("q").cloned().unwrap_or_default(),
                            state: state.into(),
                            status: q.get("status").cloned().unwrap_or_default(),
                            sort: q
                                .get("sort")
                                .filter(|k| {
                                    ["id", "state", "version", "sealed", "rows", "blocking"].contains(&k.as_str())
                                })
                                .cloned()
                                .unwrap_or_else(|| "sealed".into()),
                            desc: q.get("dir").map(String::as_str) == Some("desc"),
                            page: page_no,
                        };
                        let (mut rows, note) = self.rows(&all, &lq.q);
                        let mut statuses: Vec<String> = rows.iter().map(|r| r.label.clone()).collect();
                        statuses.sort();
                        statuses.dedup();
                        if !lq.status.is_empty() {
                            rows.retain(|r| r.label == lq.status);
                        }
                        // Stable sort: ties keep the order the service gave (oldest first).
                        rows.sort_by(|a, b| {
                            let o = match lq.sort.as_str() {
                                "id" => a.id.cmp(&b.id),
                                "state" => labels::state(&a.state).cmp(&labels::state(&b.state)),
                                "version" => a.version.cmp(&b.version),
                                "rows" => a.rows.cmp(&b.rows),
                                "blocking" => a.blocking.cmp(&b.blocking),
                                _ => a.sealed.cmp(&b.sealed),
                            };
                            if lq.desc {
                                o.reverse()
                            } else {
                                o
                            }
                        });
                        let matched = rows.len();
                        let pages_n = matched.div_ceil(pages::PER_PAGE).max(1);
                        let at = (page_no as usize).min(pages_n);
                        let lq = pages::ListQ { page: at as i64, ..lq };
                        let shown: Vec<pages::Row> = rows
                            .into_iter()
                            .skip((at - 1) * pages::PER_PAGE)
                            .take(pages::PER_PAGE)
                            .collect();
                        wrap(
                            200,
                            "Batches",
                            "batches",
                            pages::list(&shown, &lq, matched, all.len(), &statuses, capped, &note),
                        )
                    }
                }
            }
            (Method::Get, ["batches", id]) if is_uuid(id) => {
                match self.api.get(&token, &format!("/api/batches/{id}?page={page_no}")) {
                    Err(f) => fail(f),
                    Ok(d) => {
                        let st = d["state"].as_str().unwrap_or("");
                        let chip = format!(
                            "<span class=\"chip{}\">{}</span>",
                            labels::state_tone(st),
                            pages::esc(&labels::state(st))
                        );
                        Reply::html(
                            200,
                            pages::page_chip(
                                &format!("Batch {}", &id[..8]),
                                &chip,
                                "<a class=\"blink\" href=\"/batches\">Back to the batches</a>",
                                &pages::detail(&d, page_no, &csrf),
                                "batches",
                                Some(&me),
                            ),
                        )
                    }
                }
            }
            (Method::Post, ["batches", id, action])
                if is_uuid(id) && ["recommend", "approve", "reject"].contains(action) =>
            {
                let f = pairs(body);
                if !same(f.get("csrf").map(String::as_str).unwrap_or(""), &csrf) {
                    return bare(
                        403,
                        "Refused",
                        "batches",
                        pages::notice_d(
                            "stop",
                            "The security token (CSRF) is missing or wrong, so the server refused the request",
                            "Nothing changed. Open the batch again and retry.",
                            &btn("/batches", "Back to the batches"),
                        ),
                    );
                }
                let (Some(v), Some(dg), Some(a)) = (
                    f.get("version").and_then(|x| x.parse::<i64>().ok()),
                    f.get("digest"),
                    f.get("assessment").and_then(|x| x.parse::<i64>().ok()),
                ) else {
                    return bare(
                        400,
                        "Refused",
                        "batches",
                        pages::notice_d(
                            "stop",
                            "The request is incomplete",
                            "Nothing changed.",
                            &btn("/batches", "Back to the batches"),
                        ),
                    );
                };
                let back = btn(&format!("/batches/{id}"), "Open the batch again");
                // Step 1 (no `confirmed`): look at the batch now. If it moved, say so and stop. Else ask to confirm.
                if f.get("confirmed").map(String::as_str) != Some("yes") {
                    return match self.api.get(&token, &format!("/api/batches/{id}")) {
                        Err(e) => fail(e),
                        Ok(d) => {
                            let same_now = d["state"] == "held"
                                && d["version"].as_i64() == Some(v)
                                && d["digest"].as_str() == Some(dg)
                                && d["assessment"]["id"].as_i64() == Some(a);
                            if !same_now {
                                return bare(
                                    409,
                                    "Out of date",
                                    "batches",
                                    pages::notice_d(
                                        "stop",
                                        "This page is out of date",
                                        "The batch changed after you opened it, or someone already decided. Nothing was recorded.",
                                        &back,
                                    ),
                                );
                            }
                            let allowed = d["actions"].as_array().is_some_and(|x| x.iter().any(|y| y == action));
                            if !allowed {
                                return bare(
                                    403,
                                    "Not allowed",
                                    "batches",
                                    pages::notice_d(
                                        "stop",
                                        "You may not decide this batch",
                                        "Nothing was recorded.",
                                        &back,
                                    ),
                                );
                            }
                            let effects = d["assessment"]["impact"]["effects_total"].as_i64().unwrap_or(0);
                            wrap(
                                200,
                                labels::action_verb(action),
                                "batches",
                                pages::confirm(action, id, v, dg, a, effects, &csrf),
                            )
                        }
                    };
                }
                match self.api.decide(&token, id, action, v, dg, a) {
                    Outcome::Done => bare(
                        200,
                        "Decision recorded",
                        "batches",
                        pages::notice_d(
                            "good",
                            "Decision recorded",
                            if *action == "recommend" {
                                "A different person with the approver role must now approve. The batch stays held until then."
                            } else {
                                "The batch is no longer waiting."
                            },
                            &btn("/batches", "Back to the batches"),
                        ),
                    ),
                    Outcome::Refused(why) => bare(
                        409,
                        "Decision refused",
                        "batches",
                        pages::notice_d(
                            "stop",
                            &format!("The server refused: {why}"),
                            "The decision was not recorded. Nothing changed.",
                            &back,
                        ),
                    ),
                    Outcome::Unknown(_) => bare(
                        502,
                        "Result unknown",
                        "batches",
                        pages::notice_d(
                            "stop",
                            "Result unknown",
                            "The service did not confirm the decision. Open the batch to see its state before you try again.",
                            &back,
                        ),
                    ),
                }
            }
            _ => bare(
                404,
                "Not found",
                "batches",
                pages::notice_d(
                    "",
                    "Not found",
                    "This batch does not exist, or it is outside your domains.",
                    &btn("/batches", "Back to the batches"),
                ),
            ),
        }
    }
}

fn cookie_value(jar: &str, name: &str) -> Option<String> {
    jar.split(';')
        .filter_map(|c| c.trim().split_once('='))
        .find(|(k, _)| *k == name)
        .map(|(_, v)| v.to_string())
}

fn claims(token: &str) -> serde_json::Value {
    token
        .split('.')
        .nth(1)
        .and_then(|p| B64.decode(p).ok())
        .and_then(|b| serde_json::from_slice::<serde_json::Value>(&b).ok())
        .unwrap_or_default()
}

/// Display only. The server decides every right from the token, not from this.
fn claim_name(token: &str) -> String {
    claims(token)["preferred_username"]
        .as_str()
        .map(String::from)
        .unwrap_or_else(|| "signed in".into())
}

fn claim_roles(token: &str) -> String {
    let c = claims(token);
    let r: Vec<&str> = c["realm_access"]["roles"]
        .as_array()
        .map(|a| {
            a.iter()
                .filter_map(|x| x.as_str())
                .filter(|x| ["reviewer", "approver"].contains(x))
                .collect()
        })
        .unwrap_or_default();
    r.join(", ")
}

fn serve_one(app: &App, mut req: Request) {
    let header = |n: &str| {
        req.headers()
            .iter()
            .find(|h| h.field.as_str().as_str().eq_ignore_ascii_case(n))
            .map(|h| h.value.as_str().to_string())
            .unwrap_or_default()
    };
    let (host, jar) = (header("Host"), header("Cookie"));
    let mut body = String::new();
    {
        use std::io::Read;
        let _ = req.as_reader().take(64 * 1024).read_to_string(&mut body);
    }
    // Exactly the configured host and port. `localhost` only in loopback mode. Blocks DNS rebinding.
    let want = format!("{}:{}", app.cfg.host, app.cfg.port);
    let local = app.cfg.host == "127.0.0.1" && host == format!("localhost:{}", app.cfg.port);
    let started = Instant::now();
    let rid = random().chars().take(12).collect::<String>().replace(['-', '_'], "x");
    let (method, path) = (
        req.method().to_string(),
        req.url().split('?').next().unwrap_or("").to_string(),
    );
    let r = if host != want && !local {
        sorry(421, "Refused", &format!("Open this page as http://{want}/ ."))
    } else {
        let url = req.url().to_string();
        app.route(req.method(), &url, &jar, &body)
    };
    let mut resp = Response::from_string(r.body).with_status_code(r.status);
    let fixed = [
        ("Cache-Control", "no-store"),
        ("X-Content-Type-Options", "nosniff"),
        ("Referrer-Policy", "no-referrer"),
        ("X-Frame-Options", "DENY"),
    ];
    let csp = format!(
        "default-src 'none'; script-src {}; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'none'; base-uri 'none'",
        pages::script_hash()
    );
    let hsts = app
        .cfg
        .secure
        .then(|| ("Strict-Transport-Security".to_string(), "max-age=31536000".to_string()));
    // One JSON line per request. No query, no cookie, no body: nothing secret can reach the log.
    eprintln!(
        "{}",
        serde_json::json!({"ts": std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0),
            "request_id": rid, "method": method, "path": path, "status": r.status,
            "ms": started.elapsed().as_millis() as u64})
    );
    for (k, v) in fixed
        .iter()
        .map(|(k, v)| (k.to_string(), v.to_string()))
        .chain([("Content-Security-Policy".to_string(), csp)])
        .chain(hsts)
        .chain([("X-Request-Id".to_string(), rid)])
        .chain(r.headers)
    {
        resp.add_header(Header::from_bytes(k.as_bytes(), v.as_bytes()).expect("ASCII header"));
    }
    let _ = req.respond(resp);
}

/// Start the server. The returned handle lets a test stop it with `unblock`.
pub fn start(cfg: Config) -> Result<Arc<Server>, String> {
    check_host(&cfg.host)?;
    let server = Arc::new(Server::http((cfg.host.as_str(), cfg.port)).map_err(|e| e.to_string())?);
    let src = match &cfg.rules {
        Some(p) => std::fs::read_to_string(p).map_err(|e| format!("rules file {p}: {e}"))?,
        None => ns_rules::DEFAULT_RULES.to_string(),
    };
    let app = Arc::new(App {
        api: Api::new(&cfg.api),
        http: agent(0),
        rules: Rules::compile(&src).map_err(|e| e.to_string()),
        sessions: Mutex::default(),
        logins: Mutex::default(),
        cfg,
    });
    let s = server.clone();
    std::thread::spawn(move || {
        let inflight = Arc::new(AtomicUsize::new(0));
        for req in s.incoming_requests() {
            if inflight.fetch_add(1, Ordering::SeqCst) >= app.cfg.max_conn {
                inflight.fetch_sub(1, Ordering::SeqCst);
                let busy = Response::from_string("busy\n").with_status_code(503);
                let _ = req.respond(busy.with_header(Header::from_bytes("Retry-After", "2").expect("ASCII header")));
                continue;
            }
            let (app, inflight) = (app.clone(), inflight.clone());
            std::thread::spawn(move || {
                serve_one(&app, req);
                inflight.fetch_sub(1, Ordering::SeqCst);
            });
        }
    });
    Ok(server)
}

pub fn run(cfg: Config) -> Result<(), String> {
    start(cfg)?;
    loop {
        std::thread::park();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn purge_drops_ended_sessions_and_keeps_live_ones() {
        let sess = |secs: u64, ended: bool| Sess {
            token: "t".into(),
            name: "n".into(),
            roles: String::new(),
            csrf: "c".into(),
            until: if ended {
                Instant::now() - Duration::from_secs(secs)
            } else {
                Instant::now() + Duration::from_secs(secs)
            },
        };
        let mut m = HashMap::new();
        m.insert("old".to_string(), sess(5, true));
        m.insert("live".to_string(), sess(60, false));
        purge(&mut m);
        assert_eq!(m.keys().collect::<Vec<_>>(), ["live"]);
    }

    #[test]
    fn enc_and_dec_round_trip_any_text_and_never_panic_on_bad_escapes() {
        for t in ["", "a b", "100% sure", "é€😀", "a&b=c", "%", "%4", "%zz", "%41", "+"] {
            assert_eq!(dec(&enc(t)).replace('+', " "), t.replace('+', " "), "{t:?}");
        }
        assert_eq!(dec("%41%42"), "AB");
        assert_eq!(dec("%zz%4"), "%zz%4");
        assert_eq!(dec("%ff%fe"), "\u{fffd}\u{fffd}"); // not UTF-8: replaced, never a panic
    }

    #[test]
    fn pairs_ignores_parts_without_an_equals_sign_and_keeps_the_last_duplicate() {
        let p = pairs("a=1&b&c=%20x&a=2&&=z");
        assert_eq!(p.get("a").map(String::as_str), Some("2"));
        assert_eq!(p.get("c").map(String::as_str), Some(" x"));
        assert!(!p.contains_key("b"));
    }

    #[test]
    fn only_a_36_character_hex_and_dash_text_counts_as_an_id() {
        assert!(is_uuid("11111111-2222-3333-4444-555555555555"));
        for bad in [
            "",
            "../etc/passwd",
            "11111111-2222-3333-4444-55555555555",
            "g1111111-2222-3333-4444-555555555555",
            "%00",
        ] {
            assert!(!is_uuid(bad), "{bad}");
        }
    }

    #[test]
    fn same_compares_length_and_every_byte() {
        assert!(same("abc", "abc") && same("", ""));
        assert!(!same("abc", "abd") && !same("abc", "ab") && !same("", "a"));
    }

    #[test]
    fn cookies_are_found_by_exact_name_and_set_with_the_right_flags() {
        assert_eq!(
            cookie_value("a=1; nsui_session=xyz; b=2", SESSION).as_deref(),
            Some("xyz")
        );
        assert_eq!(cookie_value("xnsui_session=1", SESSION), None);
        assert_eq!(cookie_value("", SESSION), None);
        assert_eq!(
            cookie("n", "v", 9, false),
            "n=v; Max-Age=9; Path=/; HttpOnly; SameSite=Lax"
        );
        assert!(cookie("n", "v", 9, true).ends_with("; Secure"));
    }

    #[test]
    fn a_token_that_is_not_a_jwt_gives_a_plain_name_and_no_role() {
        for t in ["", "x", "a.b", "a.!!!.c", "a.e30.c"] {
            assert_eq!(claim_name(t), "signed in", "{t:?}");
            assert_eq!(claim_roles(t), "");
        }
    }

    #[test]
    fn random_values_are_long_and_different() {
        let (a, b) = (random(), random());
        assert!(a.len() >= 40 && a != b);
    }

    #[test]
    fn only_loopback_or_private_lan_hosts_are_accepted() {
        for ok in ["127.0.0.1", "192.168.1.9", "10.0.0.5", "172.16.3.4", "172.31.255.254"] {
            assert!(check_host(ok).is_ok(), "{ok}");
        }
        for bad in [
            "0.0.0.0",
            "100.78.182.78",
            "8.8.8.8",
            "172.32.0.1",
            "127.0.0.2",
            "localhost",
            "::1",
            "",
            "192.168.1.9:8500",
        ] {
            assert!(check_host(bad).is_err(), "{bad}");
        }
    }
}
