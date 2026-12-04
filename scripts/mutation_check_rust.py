"""Mutation check for the Rust screen (QA-02): break one security rule at a time. The hermetic tests must fail.

Run: uv run python scripts/mutation_check_rust.py [name-part]

It copies `ui-rs/` to a temporary folder (the real files are never touched), changes one line, and runs
`cargo test --lib --test hermetic`. Those tests use stub servers, so no stack must run. A change that does
not compile is reported as INVALID, never as detected. A survivor means a rule has no test.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIB = "ns-ui/src/lib.rs"

# (name, old text, new text). Each old text must appear exactly once in lib.rs.
MUTATIONS = [
    ("logout does not check the CSRF token",
     'if !same(form.get("csrf").map(String::as_str).unwrap_or(""), &s.csrf) {', "if false {"),
    ("decision does not check the CSRF token",
     'if !same(f.get("csrf").map(String::as_str).unwrap_or(""), &csrf) {', "if false {"),
    ("comparison says equal for anything", 'a.len() == b.len() && a.bytes().zip(b.bytes()).fold(0, |d, (x, y)| d | (x ^ y)) == 0', "true"),
    ("Host header is not checked", "let r = if host != want && !local {", "let r = if false {"),
    ("session id is fixed", "let id = random();", 'let id = "fixed-session-id".to_string();'),
    ("sign-in state can be used twice", ".lock().unwrap().remove(state) else {", ".lock().unwrap().get(state).cloned() else {"),
    ("sign-in is not bound to the browser", "if cookie_value(jar, LOGIN).as_deref() != Some(state.as_str()) {", "if false {"),
    ("cookie loses HttpOnly", "Path=/; HttpOnly; SameSite=Lax{s}", "Path=/; SameSite=Lax{s}"),
    ("cookie loses Secure on https", 'let s = if secure { "; Secure" } else { "" };', 'let s = "";'),
    ("HSTS is not sent on https", '.then(|| ("Strict-Transport-Security".to_string(), "max-age=31536000".to_string()));',
     '.then(|| ("X-Unused".to_string(), "x".to_string()));'),
    ("no nosniff header", '("X-Content-Type-Options", "nosniff"),', ""),
    ("no frame ban", '("X-Frame-Options", "DENY"),', ""),
    ("no in-flight cap", "if inflight.fetch_add(1, Ordering::SeqCst) >= app.cfg.max_conn {", "if false {"),
    ("ended sessions are never purged", "    m.retain(|_, x| x.until > Instant::now());\n", ""),
    ("session outlives the cap", ".min(self.cfg.max_session_secs)", ""),
]


def cargo(work: Path, target: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {"PATH": __import__("os").environ["PATH"], "HOME": __import__("os").environ["HOME"],
           "CARGO_TARGET_DIR": str(target), "CARGO_TERM_COLOR": "never"}
    return subprocess.run(["cargo", *args, "--offline"], cwd=work / "ui-rs", env=env, text=True,
                          capture_output=True, check=False)


def main() -> int:
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    tmp = Path(tempfile.mkdtemp())
    target = tmp / "target"
    try:
        work = tmp / "w"
        shutil.copytree(ROOT / "ui-rs", work / "ui-rs", ignore=shutil.ignore_patterns("target"))
        src = (work / "ui-rs" / LIB)
        original = src.read_text()
        tests = ["test", "--lib", "--test", "hermetic"]
        base = cargo(work, target, *tests)
        if base.returncode != 0:
            print("baseline fails, fix it first\n" + base.stdout[-1500:] + base.stderr[-1500:])
            return 2
        print("baseline: pass")
        bad = 0
        for name, old, new in MUTATIONS:
            if only not in name:
                continue
            assert original.count(old) == 1, f"{name}: text must appear once, found {original.count(old)}"
            src.write_text(original.replace(old, new, 1))
            built = cargo(work, target, *tests, "--no-run")
            if built.returncode != 0:
                print(f"INVALID   {name} (does not compile)")
                bad += 1
                continue
            ran = cargo(work, target, *tests)
            verdict = "detected" if ran.returncode != 0 else "SURVIVED"
            bad += verdict == "SURVIVED"
            print(f"{verdict:9} {name}")
        src.write_text(original)
        print(f"{'done' if not bad else str(bad) + ' not detected or invalid'}")
        return 1 if bad else 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
