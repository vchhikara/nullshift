//! `ns-ui`: the Rust review UI. Listens on 127.0.0.1, or on one private LAN address with NS_LAN_IP. See ADR-0014.
fn main() {
    let cfg = match ns_ui::Config::from_env() {
        Ok(c) => c,
        Err(e) => {
            eprintln!("ns-ui: {e}");
            std::process::exit(2);
        }
    };
    eprintln!(
        "ns-ui: http://{}:{}/batches (API {}, sign-in {})",
        cfg.host, cfg.port, cfg.api, cfg.realm
    );
    if cfg.host != "127.0.0.1" {
        eprintln!("ns-ui: LAN mode. This page uses plain HTTP: the sign-in password and the session cookie cross the network in clear text.");
    }
    if let Err(e) = ns_ui::run(cfg) {
        eprintln!("ns-ui: {e}");
        std::process::exit(1);
    }
}
