//! Rust review UI (ADR-0014). One process, 127.0.0.1 only.
//!
//! Sign-in: OIDC code flow with PKCE (client `nullshift-ui`). The access token stays in this
//! process. The browser holds an opaque cookie and a CSRF token. Decisions go to the review
//! app's `/api` with the values the page showed. Any error means "nothing changed", never a release.
mod api;
mod pages;

pub use api::{agent, Api, Fail, Outcome};
use base64::{engine::general_purpose::URL_SAFE_NO_PAD as B64, Engine};
use ns_rules::Rules;
use sha2::{Digest, Sha256};
use std::collections::HashMap;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};
use tiny_http::{Header, Method, Request, Response, Server};

const SESSION: &str = "nsui_session";
const LOGIN: &str = "nsui_login";
const CLIENT: &str = "nullshift-ui";

#[derive(Clone)]
pub struct Config {
    pub port: u16,
    pub api: String,
    pub realm: String,
    pub rules: Option<String>,
}

impl Config {
    pub fn from_env() -> Config {
        let e = |k: &str, d: &str| std::env::var(k).unwrap_or_else(|_| d.to_string());
        let kc = e("NS_KC_URL", "http://127.0.0.1:8180");
        Config {
            port: e("NS_UI_PORT", "8500").parse().unwrap_or(8500),
            api: e("NS_UI_API", "http://127.0.0.1:8400"),
            realm: format!("{}/realms/nullshift", kc.trim_end_matches('/')),
            rules: std::env::var("NS_UI_RULES").ok(),
        }
    }
}

struct Sess {
    token: String,
    name: String,
    csrf: String,
    until: Instant,
}

struct App {
    cfg: Config,
    api: Api,
    http: ureq::Agent,
    rules: Result<Rules, String>,
    sessions: Mutex<HashMap<String, Sess>>,
    logins: Mutex<HashMap<String, (String, Instant)>>,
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

fn cookie(name: &str, value: &str, age: u64) -> String {
    format!("{name}={value}; Max-Age={age}; Path=/; HttpOnly; SameSite=Lax")
}

fn sorry(status: u16, title: &str, text: &str) -> Reply {
    Reply::html(
        status,
        pages::page(title, &format!("<section><p>{}</p></section>", pages::esc(text)), None),
    )
}

impl App {
    fn session(&self, jar: &str) -> Option<(String, String, String)> {
        let id = cookie_value(jar, SESSION)?;
        let mut m = self.sessions.lock().unwrap();
        match m.get(&id) {
            Some(s) if s.until > Instant::now() => Some((s.token.clone(), s.name.clone(), s.csrf.clone())),
            Some(_) => {
                m.remove(&id);
                None
            }
            None => None,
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
        Reply::go(&url).with("Set-Cookie", cookie(LOGIN, &state, 300))
    }

    fn redirect(&self) -> String {
        format!("http://127.0.0.1:{}/callback", self.cfg.port)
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
            return fail("The sign-in is unknown or used");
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
        let life = v["expires_in"].as_u64().unwrap_or(60).min(900);
        // A new id at every sign-in: an id planted before sign-in is never accepted.
        let id = random();
        let s = Sess {
            token: token.into(),
            name: user_name(token),
            csrf: random(),
            until: Instant::now() + Duration::from_secs(life),
        };
        self.sessions.lock().unwrap().insert(id.clone(), s);
        Reply::go("/batches")
            .with("Set-Cookie", clear)
            .with("Set-Cookie", cookie(SESSION, &id, life))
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
            return sorry(403, "Refused", "The CSRF token is missing or wrong.");
        }
        m.remove(&id);
        let back = enc(&format!("http://127.0.0.1:{}/signed-out", self.cfg.port));
        Reply::go(&format!(
            "{}/protocol/openid-connect/logout?client_id={CLIENT}&post_logout_redirect_uri={back}",
            self.cfg.realm
        ))
        .with(
            "Set-Cookie",
            format!("{SESSION}=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax"),
        )
    }

    fn rows(&self, d: &serde_json::Value, q: &str) -> (Vec<pages::Row>, String) {
        let mut note = String::new();
        let mut out = vec![];
        for r in d["rows"].as_array().cloned().unwrap_or_default() {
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
            (Method::Get, "/") => return Reply::go("/batches"),
            (Method::Get, "/login") => return self.login(),
            (Method::Get, "/callback") => return self.callback(&q, jar),
            (Method::Post, "/logout") => return self.logout(jar, &pairs(body)),
            (Method::Get, "/signed-out") => {
                return Reply::html(
                    200,
                    pages::page(
                        "Signed out",
                        "<section><p>You are signed out. <a href=\"/login\">Sign in again</a>.</p></section>",
                        None,
                    ),
                )
            }
            _ => {}
        }
        let Some((token, name, csrf)) = self.session(jar) else {
            return Reply::go("/login");
        };
        let me = Some((name.as_str(), csrf.as_str()));
        let wrap = |status: u16, title: &str, html: String| Reply::html(status, pages::page(title, &html, me));
        let fail = |f: Fail| match f {
            Fail::Unauthorized => Reply::go("/login").with(
                "Set-Cookie",
                format!("{SESSION}=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax"),
            ),
            Fail::Other(404, _) => wrap(
                404,
                "Not found",
                "<section><p>No such batch in your scope.</p></section>".into(),
            ),
            Fail::Other(c, t) => wrap(
                502,
                "The review service refused",
                format!(
                    "<section><p>It answered {c}: {}. Nothing changed.</p></section>",
                    pages::esc(&t)
                ),
            ),
            Fail::Down(e) => wrap(
                502,
                "The review service is not reachable",
                format!("<section><p>{}. Nothing changed.</p></section>", pages::esc(&e)),
            ),
        };
        let parts: Vec<&str> = path.trim_matches('/').split('/').collect();
        match (method, parts.as_slice()) {
            (Method::Get, ["batches"]) => match self.api.get(&token, &format!("/api/batches?page={page_no}")) {
                Err(f) => fail(f),
                Ok(d) => {
                    let query = q.get("q").cloned().unwrap_or_default();
                    let (rows, note) = self.rows(&d, &query);
                    let html = pages::list(
                        &rows,
                        &query,
                        d["page"].as_i64().unwrap_or(1),
                        d["pages"].as_i64().unwrap_or(1),
                        d["total"].as_i64().unwrap_or(0),
                        &note,
                    );
                    wrap(200, "Held batches", html)
                }
            },
            (Method::Get, ["batches", id]) if is_uuid(id) => {
                match self.api.get(&token, &format!("/api/batches/{id}?page={page_no}")) {
                    Err(f) => fail(f),
                    Ok(d) => wrap(200, &format!("Batch {}", &id[..8]), pages::detail(&d, page_no, &csrf)),
                }
            }
            (Method::Post, ["batches", id, action])
                if is_uuid(id) && ["recommend", "approve", "reject"].contains(action) =>
            {
                let f = pairs(body);
                if !same(f.get("csrf").map(String::as_str).unwrap_or(""), &csrf) {
                    return wrap(
                        403,
                        "Refused",
                        "<section><p>The CSRF token is missing or wrong. Nothing changed.</p></section>".into(),
                    );
                }
                let (Some(v), Some(dg), Some(a)) = (
                    f.get("version").and_then(|x| x.parse::<i64>().ok()),
                    f.get("digest"),
                    f.get("assessment").and_then(|x| x.parse::<i64>().ok()),
                ) else {
                    return wrap(
                        400,
                        "Refused",
                        "<section><p>Version, digest and assessment are required. Nothing changed.</p></section>"
                            .into(),
                    );
                };
                let back = format!("<a href=\"/batches/{id}\">Open the batch again</a>");
                match self.api.decide(&token, id, action, v, dg, a) {
                    Outcome::Done => wrap(200, "Decision recorded", format!("<section><p>{} recorded for version {v}. <a href=\"/batches\">Back to the list</a>.</p></section>", pages::esc(action))),
                    Outcome::Refused(why) => wrap(409, "Decision refused", format!("<section><p>{}. Nothing changed. {back}.</p></section>", pages::esc(&why))),
                    Outcome::Unknown(why) => wrap(502, "Result unknown", format!("<section><p class=\"stop\">The UI cannot tell if the decision was recorded: {}. The UI does not retry. {back} to see the state.</p></section>", pages::esc(&why))),
                }
            }
            _ => wrap(
                404,
                "Not found",
                "<section><p>There is nothing here.</p></section>".into(),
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

/// Display name only. The server decides every right from the token, not from this.
fn user_name(token: &str) -> String {
    token
        .split('.')
        .nth(1)
        .and_then(|p| B64.decode(p).ok())
        .and_then(|b| serde_json::from_slice::<serde_json::Value>(&b).ok())
        .and_then(|v| v["preferred_username"].as_str().map(String::from))
        .unwrap_or_else(|| "signed in".into())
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
    let r = if host != format!("127.0.0.1:{}", app.cfg.port) && host != format!("localhost:{}", app.cfg.port) {
        sorry(421, "Refused", "Use http://127.0.0.1 to open this page.") // blocks DNS rebinding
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
        (
            "Content-Security-Policy",
            "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
        ),
    ];
    for (k, v) in fixed
        .iter()
        .map(|(k, v)| (k.to_string(), v.to_string()))
        .chain(r.headers)
    {
        resp.add_header(Header::from_bytes(k.as_bytes(), v.as_bytes()).expect("ASCII header"));
    }
    let _ = req.respond(resp);
}

/// Start the server. The returned handle lets a test stop it with `unblock`.
pub fn start(cfg: Config) -> Result<Arc<Server>, String> {
    let server = Arc::new(Server::http(("127.0.0.1", cfg.port)).map_err(|e| e.to_string())?);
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
        for req in s.incoming_requests() {
            let app = app.clone();
            std::thread::spawn(move || serve_one(&app, req));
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
