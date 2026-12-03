//! LAN mode, against a started LAN stack: `scripts/dev.sh start --lan`, then
//! `NS_LAN_IP=<address> cargo test --test lan -- --ignored`. It does not start a UI itself.
//! It checks the sign-in through the LAN address, the admin block, the Host check, and that the
//! loopback-only services refuse connections on the LAN address.
mod common;
use common::*;
use std::net::{SocketAddr, TcpStream};
use std::time::Duration;

fn lan() -> String {
    std::env::var("NS_LAN_IP").expect("set NS_LAN_IP to the address used by `dev.sh start --lan`")
}

fn open(ip: &str, port: u16) -> bool {
    let a: SocketAddr = format!("{ip}:{port}").parse().unwrap();
    TcpStream::connect_timeout(&a, Duration::from_secs(2)).is_ok()
}

#[test]
#[ignore = "needs the LAN stack: NS_LAN_IP=<address> cargo test --test lan -- --ignored"]
fn lan_sign_in_uses_the_lan_host_everywhere() {
    let (ip, ui, kc) = (
        lan(),
        format!("http://{}:8500", lan()),
        format!("http://{}:8180", lan()),
    );
    // the sign-in redirect names the LAN host for Keycloak and for the callback
    let r = call("GET", &format!("{ui}/login"), &Jar::new(), None);
    assert!(
        r.location
            .starts_with(&format!("{kc}/realms/nullshift/protocol/openid-connect/auth?")),
        "{}",
        r.location
    );
    assert!(
        r.location
            .contains(&format!("redirect_uri=http%3A%2F%2F{ip}%3A8500%2Fcallback")),
        "{}",
        r.location
    );
    assert!(r.location.contains("code_challenge_method=S256"));
    // the Keycloak login page is served on the LAN host and posts back to it
    let mut jar = Jar::new();
    keep(&mut jar, &r);
    let page = call("GET", &r.location, &Jar::new(), None);
    assert_eq!(page.status, 200);
    assert!(
        page.body
            .contains(&format!("action=\"{kc}/realms/nullshift/login-actions/authenticate")),
        "login form action"
    );
    // a full login through the LAN address, then the pages work and the cookie is HttpOnly + SameSite=Lax, no Secure
    let jar = sign_in_at(&ui, "rita");
    let list = call("GET", &format!("{ui}/batches"), &jar, None);
    assert_eq!(list.status, 200);
    assert!(
        text(&list.body).contains("Signed in as") && list.body.contains("Held batches")
            || list.body.contains("Batches")
    );
    let raw = ureq_set_cookie(&format!("{ui}/login"));
    assert!(
        raw.contains("HttpOnly") && raw.contains("SameSite=Lax") && !raw.contains("Secure"),
        "{raw}"
    );
    // logout goes back through the LAN host
    let csrf = field(&list.body, "csrf");
    let out = call("POST", &format!("{ui}/logout"), &jar, Some(&format!("csrf={csrf}")));
    assert_eq!(out.status, 303);
    assert!(
        out.location
            .starts_with(&format!("{kc}/realms/nullshift/protocol/openid-connect/logout?")),
        "{}",
        out.location
    );
    assert!(out.location.contains(&format!(
        "post_logout_redirect_uri=http%3A%2F%2F{ip}%3A8500%2Fsigned-out"
    )));
}

fn ureq_set_cookie(url: &str) -> String {
    let r = ns_ui::agent(0).get(url).call().unwrap();
    r.headers()
        .get_all("set-cookie")
        .iter()
        .map(|v| v.to_str().unwrap_or(""))
        .collect::<Vec<_>>()
        .join(" | ")
}

#[test]
#[ignore = "needs the LAN stack: NS_LAN_IP=<address> cargo test --test lan -- --ignored"]
fn lan_host_check_admin_block_and_closed_ports() {
    let (ip, ui, kc) = (
        lan(),
        format!("http://{}:8500", lan()),
        format!("http://{}:8180", lan()),
    );
    // Host check: exactly the configured host and port
    for bad in [
        "evil.example:8500",
        "127.0.0.1:8500",
        &format!("{ip}:8501"),
        "localhost:8500",
    ] {
        let r = ns_ui::agent(0)
            .get(&format!("{ui}/batches"))
            .header("Host", bad)
            .call()
            .unwrap();
        assert_eq!(r.status().as_u16(), 421, "UI accepted Host {bad}");
    }
    let r = ns_ui::agent(0)
        .get(&format!("{kc}/realms/nullshift"))
        .header("Host", "evil.example:8180")
        .call()
        .unwrap();
    assert_eq!(r.status().as_u16(), 421);
    // the proxy blocks admin paths, metrics, health, the master realm and the password grant
    for path in [
        "/admin/",
        "/admin/realms",
        "/realms/master",
        "/realms/master/protocol/openid-connect/certs",
        "/metrics",
        "/health/ready",
        "/%61dmin/realms",
        "//admin/realms",
    ] {
        let r = ns_ui::agent(0).get(&format!("{kc}{path}")).call().unwrap();
        assert_eq!(r.status().as_u16(), 403, "{path} must be blocked");
    }
    let pw = ns_ui::agent(0)
        .post(&format!("{kc}/realms/nullshift/protocol/openid-connect/token"))
        .header("Content-Type", "application/x-www-form-urlencoded")
        .send("grant_type=password&client_id=nullshift-api&username=rita&password=x")
        .unwrap();
    assert_eq!(pw.status().as_u16(), 403);
    assert_eq!(
        ns_ui::agent(0)
            .get(&format!("{kc}/realms/nullshift/.well-known/openid-configuration"))
            .call()
            .unwrap()
            .status()
            .as_u16(),
        200
    );
    // open on the LAN address: only the UI and the Keycloak proxy
    assert!(open(&ip, 8500) && open(&ip, 8180));
    // closed on the LAN address: the review app, the database, Keycloak's own socket is loopback-only
    assert!(!open(&ip, 8400), "the review app must not listen on the LAN address");
    assert!(!open(&ip, 54329), "the database must not listen on the LAN address");
    // and the UI is not on loopback in LAN mode (it is bound to one address, not 0.0.0.0)
    assert!(
        !open("127.0.0.1", 8500),
        "the UI must not also listen on loopback or on all addresses"
    );
    // Keycloak itself still answers on loopback for the launcher
    assert!(open("127.0.0.1", 8180) && open("127.0.0.1", 8400));
}
