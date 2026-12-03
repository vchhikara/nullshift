//! Client of the review app's `/api` routes. Bearer token only. No retry anywhere.
use serde_json::{json, Value};
use std::time::Duration;

pub struct Api {
    agent: ureq::Agent,
    base: String,
}

/// What happened to a decision. `Unknown` means the UI cannot tell: it never retries.
#[derive(Debug, PartialEq)]
pub enum Outcome {
    Done,
    Refused(String),
    Unknown(String),
}

#[derive(Debug)]
pub enum Fail {
    /// The token was refused (401). The session must end.
    Unauthorized,
    Other(u16, String),
    Down(String),
}

pub fn agent(redirects: u32) -> ureq::Agent {
    ureq::Agent::config_builder()
        .http_status_as_error(false)
        .max_redirects(redirects)
        .timeout_global(Some(Duration::from_secs(10)))
        .build()
        .into()
}

impl Api {
    pub fn new(base: &str) -> Api {
        Api {
            agent: agent(0),
            base: base.trim_end_matches('/').to_string(),
        }
    }

    fn read(r: Result<ureq::http::Response<ureq::Body>, ureq::Error>) -> Result<(u16, String), String> {
        let mut r = r.map_err(|e| e.to_string())?;
        let code = r.status().as_u16();
        let text = r.body_mut().read_to_string().map_err(|e| e.to_string())?;
        Ok((code, text))
    }

    /// Unauthenticated probe of a plain-text route (the health check of the review service).
    pub fn get_plain(&self, path: &str) -> Result<(), String> {
        match Self::read(self.agent.get(&format!("{}{path}", self.base)).call()) {
            Ok((200, _)) => Ok(()),
            Ok((c, _)) => Err(format!("the review service answered {c}")),
            Err(e) => Err(e),
        }
    }

    pub fn get(&self, token: &str, path: &str) -> Result<Value, Fail> {
        let r = self
            .agent
            .get(&format!("{}{path}", self.base))
            .header("Authorization", &format!("Bearer {token}"))
            .call();
        match Self::read(r) {
            Err(e) => Err(Fail::Down(e)),
            Ok((200, t)) => serde_json::from_str(&t).map_err(|e| Fail::Other(200, format!("bad JSON: {e}"))),
            Ok((401, _)) => Err(Fail::Unauthorized),
            Ok((c, t)) => Err(Fail::Other(c, detail(&t))),
        }
    }

    /// Post one decision with exactly the values the page showed.
    pub fn decide(&self, token: &str, id: &str, action: &str, version: i64, digest: &str, assessment: i64) -> Outcome {
        let body = json!({"version": version, "digest": digest, "assessment": assessment}).to_string();
        let r = self
            .agent
            .post(&format!("{}/api/batches/{id}/{action}", self.base))
            .header("Authorization", &format!("Bearer {token}"))
            .header("Content-Type", "application/json")
            .send(body.as_str());
        match Self::read(r) {
            Ok((200, t)) if serde_json::from_str::<Value>(&t).is_ok_and(|v| v["ok"] == true) => Outcome::Done,
            Ok((409, t)) => Outcome::Refused(detail(&t)),
            Ok((c, t)) => Outcome::Unknown(format!("the server answered {c}: {}", detail(&t))),
            Err(e) => Outcome::Unknown(e),
        }
    }
}

/// The server's `error` or `detail` text, or a short cut of the raw body.
fn detail(t: &str) -> String {
    serde_json::from_str::<Value>(t)
        .ok()
        .and_then(|v| v["error"].as_str().or(v["detail"].as_str()).map(String::from))
        .unwrap_or_else(|| t.chars().take(200).collect())
}
