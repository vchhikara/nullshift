//! HTML for the UI. Every value from the API goes through `esc`.
use serde_json::Value;

pub fn esc(s: &str) -> String {
    s.chars().fold(String::with_capacity(s.len()), |mut o, c| {
        match c {
            '&' => o.push_str("&amp;"),
            '<' => o.push_str("&lt;"),
            '>' => o.push_str("&gt;"),
            '"' => o.push_str("&quot;"),
            '\'' => o.push_str("&#39;"),
            _ => o.push(c),
        }
        o
    })
}

const CSS: &str = "\
:root{color-scheme:light dark;--bg:#f5f5f7;--card:#fff;--ink:#1d1d1f;--mute:#6e6e73;--line:#d2d2d7;--blue:#0066cc;--green:#1d8a3d;--red:#c9272d;--amber:#8a5a00}\
@media(prefers-color-scheme:dark){:root{--bg:#000;--card:#1c1c1e;--ink:#f5f5f7;--mute:#a1a1a6;--line:#38383a;--blue:#2997ff;--green:#30d158;--red:#ff6961;--amber:#ffb340}}\
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.47 -apple-system,BlinkMacSystemFont,'SF Pro Text','Inter','Segoe UI',system-ui,sans-serif;-webkit-font-smoothing:antialiased}\
a.skip{position:absolute;left:-999px}a.skip:focus{position:static;display:block;padding:.5rem 1rem}\
header{position:sticky;top:0;z-index:2;background:color-mix(in srgb,var(--bg) 78%,transparent);backdrop-filter:saturate(180%) blur(20px);-webkit-backdrop-filter:saturate(180%) blur(20px);border-bottom:1px solid var(--line)}\
header>div{max-width:980px;margin:0 auto;padding:0 22px;height:52px;display:flex;align-items:center;gap:24px}\
header .brand{font-weight:600;letter-spacing:-.01em}header nav{display:flex;gap:20px;font-size:14px}header form{margin:0 0 0 auto;display:flex;align-items:center;gap:12px;font-size:14px;color:var(--mute)}\
main{max-width:980px;margin:0 auto;padding:44px 22px 80px}\
h1{font-size:40px;line-height:1.1;letter-spacing:-.022em;font-weight:700;margin:0 0 8px}h2{font-size:24px;letter-spacing:-.016em;font-weight:600;margin:0 0 12px}\
.lede{color:var(--mute);margin:0 0 32px;max-width:40em}\
section{background:var(--card);border-radius:18px;padding:24px 28px;margin:0 0 20px;box-shadow:0 1px 2px rgba(0,0,0,.04),0 8px 24px rgba(0,0,0,.04)}\
a{color:var(--blue);text-decoration:none}a:hover{text-decoration:underline}\
a:focus-visible,button:focus-visible,input:focus-visible{outline:3px solid var(--blue);outline-offset:2px;border-radius:8px}\
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}caption{text-align:left;color:var(--mute);font-size:14px;padding:0 0 8px}\
th,td{text-align:left;padding:11px 12px;border-bottom:1px solid var(--line);font-size:15px}thead th{color:var(--mute);font-weight:500;font-size:13px}tbody tr:last-child>*{border-bottom:0}td.n,th.n{text-align:right}\
code{font:13px ui-monospace,'SF Mono',Menlo,monospace;word-break:break-all;color:var(--mute)}\
.chip{display:inline-block;padding:2px 10px;border-radius:980px;font-size:13px;font-weight:500;background:color-mix(in srgb,var(--green) 14%,transparent);color:var(--green)}\
.chip.bad{background:color-mix(in srgb,var(--red) 14%,transparent);color:var(--red)}.chip.warn{background:color-mix(in srgb,var(--amber) 16%,transparent);color:var(--amber)}\
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:20px;margin:0 0 16px}.facts div{display:flex;flex-direction:column}.facts b{font-size:28px;font-weight:600;letter-spacing:-.02em}.facts span{color:var(--mute);font-size:14px}\
button,.btn{font:inherit;font-size:15px;font-weight:500;border:0;border-radius:980px;padding:9px 22px;margin:4px 8px 4px 0;cursor:pointer;background:var(--blue);color:#fff;transition:transform 100ms ease-out,opacity 100ms}\
button:active{transform:scale(.97)}button.quiet{background:transparent;color:var(--blue);padding:4px 8px;margin:0}button.danger{background:transparent;color:var(--red);box-shadow:inset 0 0 0 1.5px var(--red)}button.go{background:var(--green)}\
.pager{display:flex;gap:16px;align-items:center;margin-top:12px;color:var(--mute);font-size:14px}\
form.find{display:flex;gap:8px;margin:0 0 20px}input[type=search]{font:inherit;font-size:15px;padding:8px 14px;border-radius:10px;border:1px solid var(--line);background:var(--card);color:var(--ink);min-width:16em}\
.note{border-left:3px solid var(--amber);padding:6px 14px;margin:0 0 20px;color:var(--mute)}.stop{border-left-color:var(--red)}\
@media(prefers-reduced-motion:reduce){*{transition:none!important}}\
@media(max-width:640px){h1{font-size:32px}section{padding:18px}}";

pub fn page(title: &str, body: &str, signed_in: Option<(&str, &str)>) -> String {
    let out = signed_in
        .map(|(name, csrf)| {
            format!(
                "<form method=\"post\" action=\"/logout\"><input type=\"hidden\" name=\"csrf\" value=\"{}\">\
                 <span>{}</span><button class=\"quiet\" type=\"submit\">Sign out</button></form>",
                esc(csrf),
                esc(name)
            )
        })
        .unwrap_or_default();
    format!(
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">\
         <meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">\
         <title>{t} - NullShift</title><style>{CSS}</style></head><body>\
         <a class=\"skip\" href=\"#main\">Skip to main content</a>\
         <header><div><span class=\"brand\">NullShift</span><nav aria-label=\"Primary\"><a href=\"/batches\">Held batches</a></nav>{out}</div></header>\
         <main id=\"main\"><h1>{t}</h1>{body}</main></body></html>",
        t = esc(title)
    )
}

fn pager(path: &str, extra: &str, n: i64, pages: i64) -> String {
    let prev = if n > 1 {
        format!("<a href=\"{path}?page={}{extra}\">Previous</a>", n - 1)
    } else {
        String::new()
    };
    let next = if n < pages {
        format!("<a href=\"{path}?page={}{extra}\">Next</a>", n + 1)
    } else {
        String::new()
    };
    format!("<nav class=\"pager\" aria-label=\"Pages\">{prev}<span>Page {n} of {pages}</span>{next}</nav>")
}

fn i(v: &Value) -> i64 {
    v.as_i64().unwrap_or(0)
}
fn s(v: &Value) -> &str {
    v.as_str().unwrap_or("")
}
fn f(v: &Value) -> String {
    let x = v.as_f64().unwrap_or(0.0);
    if x.fract() == 0.0 {
        format!("{x:.0}")
    } else {
        format!("{x:.3}")
    }
}

pub struct Row {
    pub id: String,
    pub version: i64,
    pub sealed: String,
    pub rows: i64,
    pub blocking: i64,
    pub label: String,
}

pub fn list(rows: &[Row], q: &str, n: i64, pages: i64, total: i64, notice: &str) -> String {
    let body: String = rows
        .iter()
        .map(|r| {
            let bad = if r.blocking > 0 { " bad" } else { "" };
            format!(
                "<tr><th scope=\"row\"><a href=\"/batches/{id}\">{short}</a></th><td class=\"n\">{v}</td><td>{sealed}</td>\
                 <td class=\"n\">{rows}</td><td class=\"n\">{b}</td><td><span class=\"chip{bad}\">{label}</span></td></tr>",
                id = esc(&r.id),
                short = esc(&r.id.chars().take(8).collect::<String>()),
                v = r.version,
                sealed = esc(&r.sealed),
                rows = r.rows,
                b = r.blocking,
                label = esc(&r.label)
            )
        })
        .collect();
    let note = if notice.is_empty() {
        String::new()
    } else {
        format!("<p class=\"note\" role=\"status\">{}</p>", esc(notice))
    };
    let empty = if rows.is_empty() {
        "<p>No batch on this page.</p>"
    } else {
        ""
    };
    format!(
        "<p class=\"lede\">{total} held batches wait for a decision. A decision applies to exactly the version and digest you see.</p>{note}\
         <form class=\"find\" method=\"get\" action=\"/batches\"><input type=\"search\" name=\"q\" value=\"{q}\" placeholder=\"Filter by batch id\" aria-label=\"Filter by batch id\"><button type=\"submit\">Filter</button></form>\
         <section aria-label=\"Held batches\"><table><caption>Batches waiting for a decision</caption><thead><tr>\
         <th scope=\"col\">Batch</th><th class=\"n\" scope=\"col\">Version</th><th scope=\"col\">Sealed</th><th class=\"n\" scope=\"col\">Rows</th>\
         <th class=\"n\" scope=\"col\">Blocking</th><th scope=\"col\">Status</th></tr></thead><tbody>{body}</tbody></table>{empty}{pager}</section>",
        q = esc(q),
        pager = pager("/batches", &if q.is_empty() { String::new() } else { format!("&q={}", crate::enc(q)) }, n, pages)
    )
}

fn table(caption: &str, head: &[&str], rows: Vec<Vec<String>>) -> String {
    let h: String = head
        .iter()
        .map(|c| format!("<th scope=\"col\">{}</th>", esc(c)))
        .collect();
    let b: String = rows
        .iter()
        .map(|r| {
            let cells: String = r
                .iter()
                .enumerate()
                .map(|(k, c)| {
                    if k == 0 {
                        format!("<th scope=\"row\">{c}</th>")
                    } else {
                        format!("<td>{c}</td>")
                    }
                })
                .collect();
            format!("<tr>{cells}</tr>")
        })
        .collect();
    format!(
        "<table><caption>{}</caption><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>",
        esc(caption)
    )
}

fn per_page(total: i64) -> i64 {
    // The API pages effects and changes by 25. The pager only needs the count.
    ((total + 24) / 25).max(1)
}

pub fn detail(d: &Value, n: i64, csrf: &str) -> String {
    let id = s(&d["id"]);
    let held = s(&d["state"]) == "held";
    let mut o = format!(
        "<section aria-labelledby=\"s1\"><h2 id=\"s1\">Summary</h2><div class=\"facts\"><div><b>{state}</b><span>State</span></div>\
         <div><b>{ver}</b><span>Version</span></div></div><p>Digest <code>{dig}</code></p></section>",
        state = esc(s(&d["state"])),
        ver = i(&d["version"]),
        dig = esc(s(&d["digest"]))
    );
    let a = &d["assessment"];
    if a.is_null() {
        o.push_str("<p class=\"note stop\">No assessment exists for this batch. A decision is not possible.</p>");
    } else {
        o.push_str(&evidence(a, id, n));
        o.push_str(&forms(d, a, held, csrf));
    }
    let hist: Vec<Vec<String>> = d["history"]
        .as_array()
        .map(|h| {
            h.iter()
                .map(|x| vec![esc(s(&x["at"])), esc(s(&x["actor"])), esc(s(&x["event"]))])
                .collect()
        })
        .unwrap_or_default();
    o.push_str(&format!(
        "<section aria-labelledby=\"s9\"><h2 id=\"s9\">History</h2>{}</section>",
        table("Decisions and audit entries", &["When", "Who", "Event"], hist)
    ));
    o
}

fn evidence(a: &Value, id: &str, n: i64) -> String {
    let observed: Vec<Vec<String>> = a["observed"]
        .as_array()
        .map(|r| {
            r.iter()
                .map(|x| vec![esc(s(&x["measure"])), f(&x["observed"]), f(&x["median"]), f(&x["p95"])])
                .collect()
        })
        .unwrap_or_default();
    let reasons: String = a["reasons"]
        .as_array()
        .map(|r| {
            r.iter()
                .map(|x| {
                    format!(
                        "<li>{}: observed {}, history 95th percentile {}</li>",
                        esc(s(&x["feature"])),
                        f(&x["observed"]),
                        f(&x["history_p95"])
                    )
                })
                .collect()
        })
        .unwrap_or_default();
    let reasons = if reasons.is_empty() {
        "<li>No single measure stands out.</li>".into()
    } else {
        reasons
    };
    let u = &a["uncertainty"];
    let abstain = if u["abstain"] == true {
        " Too little history: the model abstains and holds."
    } else {
        ""
    };
    let imp = &a["impact"];
    let effects: Vec<Vec<String>> = imp["effects"]
        .as_array()
        .map(|r| {
            r.iter()
                .map(|x| vec![esc(s(&x["identity"])), esc(s(&x["action"]))])
                .collect()
        })
        .unwrap_or_default();
    let plans: Vec<Vec<String>> = a["plans"]
        .as_array()
        .map(|r| {
            r.iter()
                .map(|q| vec![esc(q["plan_id"].as_str().unwrap_or("plan")), esc(&size(&q["size"]))])
                .collect()
        })
        .unwrap_or_default();
    let plans = if plans.is_empty() {
        "<p>No authorization evidence on record.</p>".to_string()
    } else {
        table("Plans on record", &["Plan", "Size"], plans)
    };
    let changes: Vec<Vec<String>> = a["changes"]
        .as_array()
        .map(|r| {
            r.iter()
                .map(|x| {
                    vec![
                        esc(s(&x["identity"])),
                        esc(&x["fields"]
                            .as_array()
                            .map(|f| f.iter().map(s).collect::<Vec<_>>().join(", "))
                            .unwrap_or_default()),
                    ]
                })
                .collect()
        })
        .unwrap_or_default();
    let path = format!("/batches/{id}");
    format!(
        "<section aria-labelledby=\"s2\"><h2 id=\"s2\">Observed and expected</h2>{obs}</section>\
         <section aria-labelledby=\"s3\"><h2 id=\"s3\">Why it was held</h2><ul>{reasons}</ul>\
         <p>Score {score:.3}, hold threshold {thr:.3} at budget {bud}. The detector recommends a hold. It cannot release.</p></section>\
         <section aria-labelledby=\"s4\"><h2 id=\"s4\">Uncertainty</h2><p>History {hd} days, calibration {cd} days. {note}.{abstain}</p></section>\
         <section aria-labelledby=\"s5\"><h2 id=\"s5\">Predicted effect on access</h2><div class=\"facts\"><div><b>{et}</b><span>Effects</span></div>\
         <div><b>{pg}</b><span>Privileged grants</span></div><div><b>{rc}</b><span>Role changes</span></div></div>{eff}{epager}</section>\
         <section aria-labelledby=\"s6\"><h2 id=\"s6\">Authorization evidence</h2>{plans}</section>\
         <section aria-labelledby=\"s7\"><h2 id=\"s7\">Changed identities</h2>{chg}{cpager}</section>",
        obs = table("Change counts today against history", &["Measure", "Observed", "Median", "95th percentile"], observed),
        score = a["score"].as_f64().unwrap_or(0.0),
        thr = a["threshold"].as_f64().unwrap_or(0.0),
        bud = esc(&a["budget"].to_string()),
        hd = i(&u["history_days"]),
        cd = i(&u["calibration_days"]),
        note = esc(s(&u["note"])),
        et = i(&imp["effects_total"]),
        pg = i(&imp["privileged_grants"]),
        rc = i(&imp["role_changes"]),
        eff = table("Effects (one page of the full list)", &["Identity", "Action"], effects),
        epager = pager(&path, "", n, per_page(i(&imp["effects_total"]))),
        chg = table("Drill-down (one page of the full list)", &["Identity", "Fields changed"], changes),
        cpager = pager(&path, "", n, per_page(i(&a["changes_total"]))),
    )
}

fn forms(d: &Value, a: &Value, held: bool, csrf: &str) -> String {
    if !held {
        return "<p class=\"note\">This batch is no longer held. No decision is possible.</p>".into();
    }
    let actions: Vec<&str> = d["actions"]
        .as_array()
        .map(|x| x.iter().map(s).collect())
        .unwrap_or_default();
    if actions.is_empty() {
        return "<p class=\"note\">Your role cannot decide on this batch.</p>".into();
    }
    let hidden = format!(
        "<input type=\"hidden\" name=\"csrf\" value=\"{}\"><input type=\"hidden\" name=\"version\" value=\"{}\">\
         <input type=\"hidden\" name=\"digest\" value=\"{}\"><input type=\"hidden\" name=\"assessment\" value=\"{}\">",
        esc(csrf),
        i(&d["version"]),
        esc(s(&d["digest"])),
        i(&a["id"])
    );
    let id = esc(s(&d["id"]));
    let btn: String = actions
        .iter()
        .map(|x| {
            let class = match *x { "approve" => "go", "reject" => "danger", _ => "" };
            let name = esc(x);
            let cap = format!("{}{}", name[..1].to_uppercase(), &name[1..]);
            format!("<form method=\"post\" action=\"/batches/{id}/{name}\" style=\"display:inline\">{hidden}<button class=\"{class}\" type=\"submit\">{cap}</button></form>")
        })
        .collect();
    format!("<section aria-labelledby=\"s8\"><h2 id=\"s8\">Decision</h2><p>A decision applies to exactly this version, digest and assessment. The server refuses it if any of them changed.</p>{btn}</section>")
}

fn size(v: &Value) -> String {
    match v {
        Value::Null => String::new(),
        Value::String(x) => x.clone(),
        other => other.to_string(),
    }
}
