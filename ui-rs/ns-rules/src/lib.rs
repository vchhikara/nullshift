//! Sandboxed Rune scripts for the review UI.
//!
//! A script may do two things only: keep or hide a held-batch row, and write the label of a row.
//! The context is `Context::with_config(false)`: the pure default modules, with printing disabled.
//! Each call has an instruction budget. A script cannot decide a release.

use rune::runtime::budget;
use rune::{Context, Diagnostics, Source, Sources, Unit, Vm};
use std::sync::Arc;

/// The rules that ship with the UI. `NS_UI_RULES` can replace them with a file the host reads.
pub const DEFAULT_RULES: &str = r#"
/// Keep a row when the search text appears in the batch id. Empty text keeps all rows.
pub fn keep(id, query) {
    query.is_empty() || id.contains(query)
}

/// Label for one row.
pub fn label(version, rows, blocking) {
    if blocking > 0 {
        format!("{} blocking, cannot be approved", blocking)
    } else if rows > 1000 {
        "large batch"
    } else {
        "clean"
    }
}
"#;

/// Instructions one call may run before the host stops it.
pub const BUDGET: usize = 100_000;

#[derive(Debug)]
pub struct RuleError(pub String);

impl std::fmt::Display for RuleError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(&self.0)
    }
}

pub struct Rules {
    vm_ctx: Arc<rune::runtime::RuntimeContext>,
    unit: Arc<Unit>,
}

fn sandbox() -> Result<Context, rune::ContextError> {
    let c = Context::with_config(false)?; // default pure modules, no stdio
    Ok(c)
}

impl Rules {
    pub fn compile(source: &str) -> Result<Rules, RuleError> {
        let err = |e: &dyn std::fmt::Display| RuleError(e.to_string());
        let ctx = sandbox().map_err(|e| err(&e))?;
        let mut sources = Sources::new();
        sources
            .insert(Source::memory(source).map_err(|e| err(&e))?)
            .map_err(|e| err(&e))?;
        let mut diag = Diagnostics::new();
        let built = rune::prepare(&mut sources)
            .with_context(&ctx)
            .with_diagnostics(&mut diag)
            .build();
        let unit = built.map_err(|e| {
            let why: Vec<String> = diag
                .diagnostics()
                .iter()
                .map(|d| match d {
                    rune::diagnostics::Diagnostic::Fatal(f) => f.to_string(),
                    _ => String::new(),
                })
                .collect();
            RuleError(format!("{e}: {}", why.join("; ")))
        })?;
        Ok(Rules {
            vm_ctx: Arc::new(ctx.runtime().map_err(|e| err(&e))?),
            unit: Arc::new(unit),
        })
    }

    fn call<A: rune::runtime::GuardedArgs, R: rune::FromValue>(&self, name: &str, args: A) -> Result<R, RuleError> {
        let mut vm = Vm::new(self.vm_ctx.clone(), self.unit.clone());
        let out = budget::with(BUDGET, || vm.call([name], args))
            .call()
            .map_err(|e| RuleError(e.to_string()))?;
        rune::from_value(out).map_err(|e| RuleError(e.to_string()))
    }

    pub fn keep(&self, id: &str, query: &str) -> Result<bool, RuleError> {
        self.call("keep", (id.to_string(), query.to_string()))
    }

    pub fn label(&self, version: i64, rows: i64, blocking: i64) -> Result<String, RuleError> {
        self.call("label", (version, rows, blocking))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn default_rules_work() {
        let r = Rules::compile(DEFAULT_RULES).unwrap();
        assert!(r.keep("abc123", "c12").unwrap());
        assert!(!r.keep("abc123", "zzz").unwrap());
        assert!(r.keep("abc123", "").unwrap());
        assert_eq!(r.label(1, 10, 0).unwrap(), "clean");
        assert_eq!(r.label(1, 5000, 0).unwrap(), "large batch");
        assert_eq!(r.label(1, 10, 2).unwrap(), "2 blocking, cannot be approved");
    }

    #[test]
    fn no_file_network_process_or_print() {
        for bad in [
            "pub fn keep(a, b) { std::fs::read_to_string(\"/etc/passwd\"); true }",
            "pub fn keep(a, b) { std::process::Command::new(\"id\"); true }",
            "pub fn keep(a, b) { std::io::println(\"x\"); true }",
            "pub fn keep(a, b) { std::time::Instant::now(); true }",
            "pub fn keep(a, b) { std::http::get(\"http://127.0.0.1\"); true }",
            "pub fn keep(a, b) { std::env::args(); true }",
        ] {
            let e = Rules::compile(bad)
                .err()
                .unwrap_or_else(|| panic!("must not compile: {bad}"));
            eprintln!("{bad} -> {e}");
            assert!(
                e.0.contains("Missing") || e.0.contains("missing") || e.0.contains("not found"),
                "{e}"
            );
        }
    }

    #[test]
    fn endless_loop_is_stopped() {
        let r = Rules::compile("pub fn keep(a, b) { loop {} }").unwrap();
        assert!(r.keep("a", "b").is_err());
    }

    #[test]
    fn wrong_return_type_is_an_error() {
        let r = Rules::compile("pub fn keep(a, b) { 5 }").unwrap();
        assert!(r.keep("a", "b").is_err());
    }
}
