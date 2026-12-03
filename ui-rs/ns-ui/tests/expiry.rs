//! Session expiry with a real clock: the UI starts with a 3-second session cap.
mod common;
use common::*;
use std::time::Duration;

#[test]
fn session_ends_and_the_page_says_so() {
    start_ui(3);
    let jar = sign_in("rita");
    assert_eq!(call("GET", &format!("{UI}/batches"), &jar, None).status, 200);
    std::thread::sleep(Duration::from_secs(4));
    let r = call("GET", &format!("{UI}/batches"), &jar, None);
    assert_eq!(r.status, 401);
    let t = text(&r.body);
    assert!(t.contains("You need to sign in again") && t.contains("Decisions you confirmed are saved"));
    assert!(r.body.contains("href=\"/login\""));
    // a decision posted after the end is not sent: it gets the same page
    let id = "00000000-0000-0000-0000-000000000000";
    let d = call(
        "POST",
        &format!("{UI}/batches/{id}/reject"),
        &jar,
        Some("csrf=x&version=0&digest=x&assessment=0&confirmed=yes"),
    );
    assert_eq!(d.status, 401);
}
