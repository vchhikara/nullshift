//! `ns-ui`: the Rust review UI. Listens on 127.0.0.1 only. See ADR-0014.
fn main() {
    let cfg = ns_ui::Config::from_env();
    eprintln!(
        "ns-ui: http://127.0.0.1:{}/batches (API {}, sign-in {})",
        cfg.port, cfg.api, cfg.realm
    );
    if let Err(e) = ns_ui::run(cfg) {
        eprintln!("ns-ui: {e}");
        std::process::exit(1);
    }
}
