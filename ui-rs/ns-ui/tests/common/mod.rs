//! Shared helpers for the live tests. They need `scripts/dev.sh start` (database, Keycloak, review app).
#![allow(dead_code)]
use ns_ui::{agent, Api, Config};
use serde_json::Value;
use std::collections::HashMap;
use std::sync::{Mutex, OnceLock};

pub const API: &str = "http://127.0.0.1:8400";
pub const KC: &str = "http://127.0.0.1:8180/realms/nullshift";
pub const UI: &str = "http://127.0.0.1:8500";
pub type Jar = HashMap<String, String>;

pub fn password() -> String {
    let p = concat!(env!("CARGO_MANIFEST_DIR"), "/../../var/secrets/kc_users");
    std::fs::read_to_string(p)
        .unwrap_or_else(|e| panic!("start the stack first (scripts/dev.sh start): {e}"))
        .trim()
        .to_string()
}

/// A token for the API (password grant of the test client, the way the Python tests do it).
pub fn token(user: &str) -> String {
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

pub struct Res {
    pub status: u16,
    pub location: String,
    pub cookies: Vec<(String, String)>,
    pub body: String,
}

pub fn call(method: &str, url: &str, jar: &Jar, form: Option<&str>) -> Res {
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

pub fn keep(jar: &mut Jar, r: &Res) {
    for (k, v) in &r.cookies {
        if v.is_empty() {
            jar.remove(k);
        } else {
            jar.insert(k.clone(), v.clone());
        }
    }
}

/// Start the UI once per test process.
pub fn start_ui(max_session_secs: u64) {
    static UI_SERVER: OnceLock<Mutex<Option<std::sync::Arc<tiny_http::Server>>>> = OnceLock::new();
    let m = UI_SERVER.get_or_init(|| Mutex::new(None));
    let mut g = m.lock().unwrap();
    if g.is_none() {
        let cfg = Config {
            host: "127.0.0.1".into(),
            port: 8500,
            api: API.into(),
            realm: KC.into(),
            rules: None,
            max_session_secs,
            secure: false,
            max_conn: 64,
        };
        *g = Some(ns_ui::start(cfg).expect("port 8500 is free: stop ns-ui first"));
    }
}

/// Sign in through the UI and the real Keycloak login page. Returns the UI cookie jar.
pub fn sign_in(user: &str) -> Jar {
    sign_in_at(UI, user)
}

/// The same sign-in against any UI base URL (the LAN test uses `http://<lan ip>:8500`).
pub fn sign_in_at(ui: &str, user: &str) -> Jar {
    let mut jar = Jar::new();
    let r = call("GET", &format!("{ui}/login"), &jar, None);
    keep(&mut jar, &r);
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
            "username={user}&password={}&credentialId=",
            ns_ui::enc(&password())
        )),
    );
    assert_eq!(sent.status, 302, "{}", sent.body);
    let done = call("GET", &sent.location, &jar, None);
    assert_eq!((done.status, done.location.as_str()), (303, "/home"), "{}", done.body);
    keep(&mut jar, &done);
    jar
}

/// A new held batch for a test that decides. Serialized so two tests never pick the same one.
pub fn fresh_batch(api: &Api, t: &str) -> String {
    static LOCK: Mutex<()> = Mutex::new(());
    let _g = LOCK.lock().unwrap();
    let root = concat!(env!("CARGO_MANIFEST_DIR"), "/../..");
    let out = std::process::Command::new("uv")
        .args(["run", "python", "scripts/dev_seed.py", "--add", "1"])
        .current_dir(root)
        .output()
        .expect("uv");
    assert!(out.status.success(), "{}", String::from_utf8_lossy(&out.stderr));
    let mut last = String::new();
    for p in 1..=40 {
        let d = api.get(t, &format!("/api/batches?page={p}")).unwrap();
        if let Some(r) = d["rows"].as_array().and_then(|r| r.last()) {
            last = r["id"].as_str().unwrap().to_string();
        }
        if p >= d["pages"].as_i64().unwrap() {
            break;
        }
    }
    last
}

/// The value of `<input name="x" value="...">` in a page.
pub fn field(body: &str, name: &str) -> String {
    body.split(&format!("name=\"{name}\" value=\""))
        .nth(1)
        .unwrap_or_else(|| panic!("no field {name}"))
        .split('"')
        .next()
        .unwrap()
        .to_string()
}

/// The visible text of a page: tags are removed, and so are the bodies of `<style>` and `<script>`.
pub fn text(html: &str) -> String {
    let mut html = html.to_string();
    for t in ["style", "script"] {
        while let Some(a) = html.find(&format!("<{t}")) {
            let end = html[a..]
                .find(&format!("</{t}>"))
                .map_or(html.len(), |e| a + e + t.len() + 3);
            html.replace_range(a..end, " ");
        }
    }
    let (mut out, mut tag) = (String::new(), false);
    for c in html.chars() {
        match c {
            '<' => {
                tag = true;
                out.push(' ');
            }
            '>' => tag = false,
            _ if !tag => out.push(c),
            _ => {}
        }
    }
    out
}

pub fn has_uuid(s: &str) -> bool {
    let b = s.as_bytes();
    (0..b.len().saturating_sub(35)).any(|i| {
        let w = &b[i..i + 36];
        w[8] == b'-'
            && w[13] == b'-'
            && w[18] == b'-'
            && w[23] == b'-'
            && w.iter()
                .enumerate()
                .all(|(k, c)| [8, 13, 18, 23].contains(&k) || c.is_ascii_hexdigit())
    })
}
