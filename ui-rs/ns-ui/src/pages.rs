//! HTML for the UI. Every value from the API goes through `esc`. Pages need no script.
use crate::labels::{self, term};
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

pub struct Me<'a> {
    pub name: &'a str,
    pub roles: &'a str,
    pub csrf: &'a str,
    pub minutes: u64,
}

pub fn page(title: &str, body: &str, active: &str, me: Option<&Me>) -> String {
    let cur = |k: &str| if k == active { " aria-current=\"page\"" } else { "" };
    let who = me
        .map(|m| {
            format!(
                "<div class=\"who\"><span>Signed in as <strong>{}</strong>{}. {}</span>\
                 <form method=\"post\" action=\"/logout\"><input type=\"hidden\" name=\"csrf\" value=\"{}\">\
                 <button class=\"quiet\" type=\"submit\">Sign out</button></form></div>",
                esc(m.name),
                if m.roles.is_empty() {
                    String::new()
                } else {
                    format!(" ({})", esc(m.roles))
                },
                if m.minutes <= 1 {
                    "Your session ends in less than a minute.".to_string()
                } else {
                    format!("Your session ends in {} minutes.", m.minutes)
                },
                esc(m.csrf)
            )
        })
        .unwrap_or_default();
    let nav = if me.is_some() {
        format!(
            "<nav aria-label=\"Primary\"><a href=\"/batches\"{}>Batches</a><a href=\"/log\"{}>Decision log</a><a href=\"/glossary\"{}>Glossary</a></nav>",
            cur("batches"),
            cur("log"),
            cur("glossary")
        )
    } else {
        format!(
            "<nav aria-label=\"Primary\"><a href=\"/glossary\"{}>Glossary</a></nav>",
            cur("glossary")
        )
    };
    format!(
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">\
         <meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">\
         <title>{t} - NullShift review</title><style>{css}</style></head><body>\
         <a class=\"skip\" href=\"#main\">Skip to main content</a>\
         <header class=\"top\"><div class=\"bar\"><span class=\"brand\">NullShift review</span>{nav}{who}</div></header>\
         <main id=\"main\" tabindex=\"-1\"><h1>{t}</h1>{body}</main></body></html>",
        t = esc(title),
        css = crate::theme::css()
    )
}

/// A simple message card. `kind` is "", "stop" or "good". `body` is trusted HTML built by the caller.
pub fn message(kind: &str, heading: &str, body: &str) -> String {
    format!(
        "<div class=\"note {kind}\" role=\"{}\"><h2>{}</h2>{body}</div>",
        if kind == "stop" { "alert" } else { "status" },
        esc(heading)
    )
}

fn pager(base: &str, n: i64, pages: i64) -> String {
    let join = if base.contains('?') { '&' } else { '?' };
    let prev = if n > 1 {
        format!("<a href=\"{base}{join}page={}\">Previous page</a>", n - 1)
    } else {
        String::new()
    };
    let next = if n < pages {
        format!("<a href=\"{base}{join}page={}\">Next page</a>", n + 1)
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

/// A placeholder name from demo evidence: 1 to 40 letters, digits, space, dot, hyphen or apostrophe.
/// Anything else is dropped, so a bad value never reaches a page.
pub fn demo_name(v: &Value) -> Option<&str> {
    let n = v.as_str()?;
    let ok = (1..=40).contains(&n.chars().count())
        && n.chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, ' ' | '.' | '-' | '\''));
    ok.then_some(n)
}

/// The cell for one person: "Name (emp-code)" when the evidence carries a name, else the code alone. Escaped.
fn person(x: &Value) -> String {
    match demo_name(&x["name"]) {
        Some(n) => esc(&format!("{n} ({})", s(&x["identity"]))),
        None => esc(s(&x["identity"])),
    }
}
fn f(v: &Value) -> String {
    let x = v.as_f64().unwrap_or(0.0);
    if x.fract() == 0.0 {
        format!("{x:.0}")
    } else {
        format!("{x:.3}")
    }
}
fn short(id: &str) -> String {
    id.chars().take(8).collect()
}

pub struct Row {
    pub id: String,
    pub version: i64,
    pub state: String,
    pub sealed: String,
    pub rows: i64,
    pub blocking: i64,
    pub label: String,
}

/// What the list page needs: the filter values, and the counts after filtering.
pub struct ListQ {
    pub q: String,
    pub state: String,
    pub status: String,
    pub sort: String,
    pub desc: bool,
    pub page: i64,
}

impl ListQ {
    pub fn url(&self, page: Option<i64>, sort: Option<(&str, bool)>) -> String {
        let (sort, desc) = sort.unwrap_or((&self.sort, self.desc));
        let mut u = format!(
            "/batches?state={}&sort={}&dir={}",
            self.state,
            sort,
            if desc { "desc" } else { "asc" }
        );
        if !self.q.is_empty() {
            u += &format!("&q={}", crate::enc(&self.q));
        }
        if !self.status.is_empty() {
            u += &format!("&status={}", crate::enc(&self.status));
        }
        if let Some(p) = page {
            u += &format!("&page={p}");
        }
        u
    }
}

pub const PER_PAGE: usize = 25;

#[allow(clippy::too_many_arguments)]
pub fn list(
    rows: &[Row],
    q: &ListQ,
    matched: usize,
    loaded: usize,
    statuses: &[String],
    capped: Option<i64>,
    notice: &str,
) -> String {
    let pages = matched.div_ceil(PER_PAGE).max(1) as i64;
    let head = |key: &str, text: &str, right: bool| {
        let (active, desc) = (q.sort == key, q.desc);
        let next_desc = active && !desc;
        let aria = if active {
            if desc {
                " aria-sort=\"descending\""
            } else {
                " aria-sort=\"ascending\""
            }
        } else {
            ""
        };
        let arrow = if active {
            if desc {
                " ▼"
            } else {
                " ▲"
            }
        } else {
            ""
        };
        format!(
            "<th scope=\"col\"{aria}{}><a href=\"{}\" title=\"Sort by {}\">{}{arrow}</a></th>",
            if right { " class=\"n\"" } else { "" },
            esc(&q.url(Some(1), Some((key, next_desc)))),
            esc(&text.to_lowercase()),
            text
        )
    };
    let body: String = rows
        .iter()
        .map(|r| {
            let size_tone = if r.blocking > 0 { " bad" } else if r.label.contains("large") { " warn" } else { "" };
            format!(
                "<tr><th scope=\"row\"><a href=\"/batches/{id}\">{short}</a></th>\
                 <td><span class=\"chip{tone}\">{state}</span></td><td class=\"n\">{v}</td><td class=\"nw\">{sealed}</td>\
                 <td class=\"n\">{rows}</td><td class=\"n\">{b}</td><td><span class=\"chip{size_tone}\">{label}</span></td></tr>",
                id = esc(&r.id),
                short = esc(&short(&r.id)),
                tone = labels::state_tone(&r.state),
                state = esc(&labels::state(&r.state)),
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
        message("", "A row script had a problem", &format!("<p>{}</p>", esc(notice)))
    };
    let cap = match capped {
        Some(total) => message(
            "",
            "Only part of the list is loaded",
            &format!(
                "<p>The list shows the first {loaded} of {} batches. Narrow it with the filters.</p>",
                if total >= 0 {
                    total.to_string()
                } else {
                    "more than that many".into()
                }
            ),
        ),
        None => String::new(),
    };
    let filtered = !q.q.is_empty() || !q.status.is_empty();
    let empty = if rows.is_empty() {
        if filtered {
            format!(
                "<p>No batch matches your filters. <a href=\"{}\">Clear the filters</a>.</p>",
                esc(&ListQ {
                    q: String::new(),
                    status: String::new(),
                    page: 1,
                    state: q.state.clone(),
                    sort: q.sort.clone(),
                    desc: q.desc
                }
                .url(None, None))
            )
        } else if q.state == "held" {
            "<p>Nothing is waiting for a decision. New held batches appear here after the next HR delivery.</p>"
                .to_string()
        } else {
            "<p>There are no batches yet.</p>".to_string()
        }
    } else {
        String::new()
    };
    let opt = |v: &str, label: &str, cur: &str| {
        format!(
            "<option value=\"{}\"{}>{}</option>",
            esc(v),
            if v == cur { " selected" } else { "" },
            esc(label)
        )
    };
    let status_opts: String = std::iter::once(opt("", "Any", &q.status))
        .chain(statuses.iter().map(|x| opt(x, x, &q.status)))
        .collect();
    let lede = if q.state == "held" {
        format!("{matched} of {loaded} {} wait for a decision. A decision applies to exactly the version and fingerprint you see.", term("held", "held batches"))
    } else {
        format!("Showing {matched} of {loaded} batches in every state.")
    };
    format!(
        "<p class=\"lede\">{lede} New to these words? See the <a href=\"/glossary\">glossary</a>.</p>{cap}{note}\
         <form class=\"find\" method=\"get\" action=\"/batches\" role=\"search\" aria-label=\"Filter batches\">\
         <label>Search by batch reference<input type=\"search\" name=\"q\" value=\"{qv}\" placeholder=\"for example e919\"></label>\
         <label>Show<select name=\"state\">{s1}{s2}</select></label>\
         <label>Size and check<select name=\"status\">{status_opts}</select></label>\
         <input type=\"hidden\" name=\"sort\" value=\"{sort}\"><input type=\"hidden\" name=\"dir\" value=\"{dir}\">\
         <button type=\"submit\">Apply</button></form>\
         <section class=\"card\" aria-label=\"Batches\"><div class=\"scroll\" tabindex=\"0\" role=\"region\" aria-label=\"Batch table, scrolls sideways on a narrow screen\">\
         <table><caption>Batches. Select a column title to sort.</caption><thead><tr>\
         {h1}{h2}{h3}{h4}{h5}{h6}<th scope=\"col\">Size and check</th></tr></thead><tbody>{body}</tbody></table></div>{empty}{pager}</section>",
        qv = esc(&q.q),
        s1 = opt("held", "Waiting for a decision", &q.state),
        s2 = opt("all", "All batches", &q.state),
        sort = esc(&q.sort),
        dir = if q.desc { "desc" } else { "asc" },
        h1 = head("id", "Batch reference", false),
        h2 = head("state", "State", false),
        h3 = head("version", "Version", true),
        h4 = head("sealed", "Sealed at", false),
        h5 = head("rows", "Employee records", true),
        h6 = head("blocking", "Blocking problems", true),
        pager = pager(&q.url(None, None), q.page, pages)
    )
}

fn table(caption: &str, head: &[&str], rows: Vec<Vec<String>>, empty: &str) -> String {
    if rows.is_empty() {
        return format!("<p>{empty}</p>");
    }
    let h: String = head.iter().map(|c| format!("<th scope=\"col\">{c}</th>")).collect();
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
        "<div class=\"scroll\" tabindex=\"0\" role=\"region\" aria-label=\"{cap}\"><table><caption>{cap}</caption><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>",
        cap = esc(caption)
    )
}

fn per_page(total: i64) -> i64 {
    ((total + 24) / 25).max(1)
}

pub fn detail(d: &Value, n: i64, csrf: &str) -> String {
    let id = s(&d["id"]);
    let state = s(&d["state"]);
    let mut o = format!(
        "<p class=\"lede\">Read the sections in order, then decide at the end. <a href=\"#decision\">Skip to the decision</a>. <a href=\"/glossary\">Glossary</a>.</p>\
         <section class=\"card\" aria-labelledby=\"s1\"><h2 id=\"s1\">About this batch</h2><div class=\"facts\">\
         <div><b><span class=\"chip{tone}\">{st}</span></b><span>State</span></div>\
         <div><b>{ver}</b><span>{vt}</span></div><div><b>{ref}</b><span>Batch reference</span></div>\
         <div><b>{asid}</b><span>{asl} number</span></div></div>\
         <p>{dt}. The decision you take applies only to this fingerprint and this version.</p><code class=\"digest\">{dig}</code></section>",
        tone = labels::state_tone(state),
        st = esc(&labels::state(state)),
        ver = i(&d["version"]),
        vt = term("version", "Version"),
        ref = esc(&short(id)),
        asid = d["assessment"]["id"].as_i64().map_or("none".to_string(), |n| n.to_string()),
        asl = term("assessment", "Assessment"),
        dt = term("digest", "Content fingerprint (digest)"),
        dig = esc(s(&d["digest"]))
    );
    let a = &d["assessment"];
    if a.is_null() {
        o.push_str(&message(
            "stop",
            "No assessment exists for this batch",
            "<p>A decision is not possible without the detector's report.</p>",
        ));
    } else {
        o.push_str(&evidence(a, id, n));
        o.push_str(&forms(d, a, state == "held", csrf));
    }
    let hist: Vec<Vec<String>> = d["history"]
        .as_array()
        .map(|h| {
            h.iter()
                .map(|x| {
                    vec![
                        esc(&s(&x["at"]).replace('T', " ")),
                        esc(&who(x)),
                        esc(&labels::event(s(&x["event"]))),
                    ]
                })
                .collect()
        })
        .unwrap_or_default();
    o.push_str(&format!(
        "<section class=\"card\" aria-labelledby=\"s9\"><h2 id=\"s9\">What has happened to this batch</h2>{}</section>",
        table(
            "Decisions and checks on this batch",
            &["When", "Who", "What"],
            hist,
            "Nothing has been recorded yet. No person has recommended, approved or rejected this batch."
        )
    ));
    o
}

/// The name of the person behind a history row. An id-like actor is never shown.
fn who(x: &Value) -> String {
    let name = x["who"].as_str().filter(|n| !n.is_empty()).unwrap_or(s(&x["actor"]));
    let idlike = name.len() >= 32 && name.bytes().all(|c| c.is_ascii_hexdigit() || c == b'-');
    if idlike {
        "Another signed-in person".into()
    } else {
        name.to_string()
    }
}

fn evidence(a: &Value, id: &str, n: i64) -> String {
    let observed: Vec<Vec<String>> = a["observed"]
        .as_array()
        .map(|r| {
            r.iter()
                .map(|x| {
                    vec![
                        esc(&labels::measure(s(&x["measure"]))),
                        f(&x["observed"]),
                        f(&x["median"]),
                        f(&x["p95"]),
                    ]
                })
                .collect()
        })
        .unwrap_or_default();
    let reasons: String = a["reasons"]
        .as_array()
        .map(|r| {
            r.iter()
                .map(|x| {
                    format!(
                        "<li>{}: {} today. Normally at most {}.</li>",
                        esc(&labels::measure(s(&x["feature"]))),
                        f(&x["observed"]),
                        f(&x["history_p95"])
                    )
                })
                .collect()
        })
        .unwrap_or_default();
    let reasons = if reasons.is_empty() {
        "<li>no single reason found. The batch is held because its overall pattern ranks as unusual.</li>".into()
    } else {
        reasons
    };
    let u = &a["uncertainty"];
    let abstain = if u["abstain"] == true {
        " There is too little history, so the system holds the batch to be safe."
    } else {
        ""
    };
    let imp = &a["impact"];
    let effects: Vec<Vec<String>> = imp["effects"]
        .as_array()
        .map(|r| {
            r.iter()
                .map(|x| vec![person(x), esc(&labels::action(s(&x["action"])))])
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
    let changes: Vec<Vec<String>> = a["changes"]
        .as_array()
        .map(|r| {
            r.iter()
                .map(|x| {
                    let values = x["values"].as_array().cloned().unwrap_or_default();
                    let shown = |v: &Value| match v {
                        Value::Null => "empty".to_string(),
                        Value::String(t) if t.is_empty() => "empty".to_string(),
                        Value::String(t) => t.clone(),
                        other => other.to_string(),
                    };
                    vec![
                        person(x),
                        esc(&x["fields"]
                            .as_array()
                            .map(|f| {
                                f.iter()
                                    .map(|k| match values.iter().find(|v| v["field"] == *k) {
                                        Some(v) => format!(
                                            "{}: {} to {}",
                                            labels::field(s(k)),
                                            shown(&v["old"]),
                                            shown(&v["new"])
                                        ),
                                        None => labels::field(s(k)),
                                    })
                                    .collect::<Vec<_>>()
                                    .join(", ")
                            })
                            .unwrap_or_default()),
                    ]
                })
                .collect()
        })
        .unwrap_or_default();
    let path = format!("/batches/{id}");
    format!(
        "<section class=\"card\" aria-labelledby=\"s2\"><h2 id=\"s2\">What the system saw today, compared with normal days</h2>{obs}</section>\
         <section class=\"card\" aria-labelledby=\"s3\"><h2 id=\"s3\">What the detector found</h2><ul class=\"plain\">{reasons}</ul>\
         <table class=\"facts-table\"><caption>Rank and impact are two separate measures</caption><thead><tr><th scope=\"col\">{sc} (a rank against this tenant's own history)</th><th scope=\"col\">Access impact (its own measure, not part of the rank)</th></tr></thead>\
         <tbody><tr><td>{score:.3} (hold threshold {thr:.3}, hold {bud} of {budv}). It is a rank, not a probability.</td><td>{ie} changes to access, {ig} privileged grants, {ir} role changes</td></tr></tbody></table>\
         <p>{verdict} The detector can never release a batch.</p></section>\
         <section class=\"card\" aria-labelledby=\"s4\"><h2 id=\"s4\">How sure the system is</h2><p>It learned from {hd} days of history and checked itself on {cd} more days. {note}.{abstain}</p></section>\
         <section class=\"card\" aria-labelledby=\"s5\"><h2 id=\"s5\">What would change in access if you approve</h2><div class=\"facts\">\
         <div><b>{et}</b><span>{ef}</span></div><div><b>{pg}</b><span>{pv}</span></div><div><b>{rc}</b><span>Role changes</span></div></div>{eff}{epager}</section>\
         <section class=\"card\" aria-labelledby=\"s6\"><h2 id=\"s6\">{pl}</h2>{plans}</section>\
         <section class=\"card\" aria-labelledby=\"s7\"><h2 id=\"s7\">People whose records changed</h2><p>Each person shows as an employee code. Demo data may add a placeholder name before it. See \"{pse}\" in the glossary.</p>{chg}{cpager}</section>",
        obs = table(
            "Counts today against past normal days",
            &["What was counted", "Today", &term("median", "Usual value"), "Highest normal value"],
            observed,
            "No counts are on record."
        ),
        sc = term("score", "Unusualness rank"),
        ie = i(&a["impact"]["effects_total"]),
        ig = i(&a["impact"]["privileged_grants"]),
        ir = i(&a["impact"]["role_changes"]),
        score = a["score"].as_f64().unwrap_or(0.0),
        thr = a["threshold"].as_f64().unwrap_or(0.0),
        verdict = if a["hold"].as_bool().unwrap_or(true) {
            "The detector recommends a hold."
        } else {
            "The detector does not recommend a hold. The batch still waits for a person."
        },
        bud = "budget",
        budv = esc(&a["budget"].to_string()),
        hd = i(&u["history_days"]),
        cd = i(&u["calibration_days"]),
        note = esc(s(&u["note"])),
        et = i(&imp["effects_total"]),
        ef = term("effect", "Changes to access"),
        pg = i(&imp["privileged_grants"]),
        pv = term("privileged", "Privileged grants"),
        rc = i(&imp["role_changes"]),
        eff = table("Changes to access (one page of the full list)", &["Person", "What would happen"], effects, "No change to access is predicted."),
        epager = pager(&path, n, per_page(i(&imp["effects_total"]))),
        pl = term("plan", "Approved plans that cover these changes"),
        plans = table("Plans on record", &["Plan", "People covered"], plans, "No plan is on record for these changes."),
        pse = labels::TERMS.iter().find(|t| t.key == "pseudonym").map(|t| t.name).unwrap_or(""),
        chg = table("Records that changed (one page of the full list)", &["Person", "What changed"], changes, "No record changes are listed."),
        cpager = pager(&path, n, per_page(i(&a["changes_total"]))),
    )
}

fn size(v: &Value) -> String {
    match v {
        Value::Null => String::new(),
        Value::String(x) => x.clone(),
        other => other.to_string(),
    }
}

fn forms(d: &Value, a: &Value, held: bool, csrf: &str) -> String {
    if !held {
        return "<section class=\"card\" id=\"decision\" aria-labelledby=\"s8\"><h2 id=\"s8\">Decision</h2><p>This batch is no longer waiting for a decision, so no decision is possible. See the history below.</p></section>".into();
    }
    let actions: Vec<&str> = d["actions"]
        .as_array()
        .map(|x| x.iter().map(s).collect())
        .unwrap_or_default();
    if actions.is_empty() {
        return "<section class=\"card\" id=\"decision\" aria-labelledby=\"s8\"><h2 id=\"s8\">Decision</h2><p>Your role cannot decide on this batch.</p></section>".into();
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
            format!(
                "<form method=\"post\" action=\"/batches/{id}/{n}\" style=\"display:inline\">{hidden}<button class=\"{class}\" type=\"submit\">{v}…</button></form>",
                n = esc(x),
                v = labels::action_verb(x)
            )
        })
        .collect();
    format!(
        "<section class=\"card\" id=\"decision\" aria-labelledby=\"s8\"><h2 id=\"s8\">Decision</h2>\
         <p>Two people decide. A reviewer {rec}, then a different person with the approver role approves. Any of them can reject. \
         Each button opens a confirmation page first. Nothing is recorded until you confirm there.</p>{btn}</section>",
        rec = "recommends"
    )
}

pub fn confirm(
    action: &str,
    id: &str,
    version: i64,
    digest: &str,
    assessment: i64,
    effects: i64,
    csrf: &str,
) -> String {
    let (what, effect) = match action {
        "approve" => ("Approve this batch", format!("Approving lets the system send {effects} changes to the identity system. This starts delivery and cannot be undone here.")),
        "reject" => ("Reject this batch", "Rejecting stops the batch. None of its changes will be sent. A rejected batch cannot be reopened.".to_string()),
        _ => ("Recommend approval of this batch", "Recommending tells an approver you checked the evidence. It does not release anything. A different person must still approve.".to_string()),
    };
    let id = esc(id);
    format!(
        "<p class=\"lede\">Check the exact payload below. The server refuses the decision if any value changed since you opened the batch.</p>\
         <section class=\"card\" aria-labelledby=\"c1\"><h2 id=\"c1\">{what}?</h2><p>{effect}</p>\
         <dl class=\"payload\"><dt>Batch reference</dt><dd>{short}</dd><dt>{vt}</dt><dd>{version}</dd>\
         <dt>{dt}</dt><dd><code>{digest}</code></dd><dt>{at}</dt><dd>number {assessment}</dd></dl>\
         <form method=\"post\" action=\"/batches/{id}/{action}\"><input type=\"hidden\" name=\"csrf\" value=\"{csrf}\">\
         <input type=\"hidden\" name=\"version\" value=\"{version}\"><input type=\"hidden\" name=\"digest\" value=\"{digest}\">\
         <input type=\"hidden\" name=\"assessment\" value=\"{assessment}\"><input type=\"hidden\" name=\"confirmed\" value=\"yes\">\
         <a class=\"btn ghost\" href=\"/batches/{id}\" autofocus>Cancel and go back</a>\
         <button type=\"submit\" class=\"{class}\">Yes, {lower}</button></form></section>",
        short = esc(&short(&id)),
        vt = "Version",
        dt = "Content fingerprint (digest)",
        at = "Assessment",
        digest = esc(digest),
        csrf = esc(csrf),
        class = match action { "approve" => "go", "reject" => "danger", _ => "" },
        lower = labels::action_verb(action).to_lowercase()
    )
}

pub fn log(d: &Value) -> String {
    let rows: Vec<Vec<String>> = d["rows"]
        .as_array()
        .map(|r| {
            r.iter()
                .map(|x| {
                    let dg = s(&x["digest"]);
                    vec![
                        esc(s(&x["at"])),
                        esc(&labels::verdict(s(&x["verdict"]))),
                        esc(s(&x["reviewer"])),
                        format!(
                            "<a href=\"/batches/{}\">{}</a>",
                            esc(s(&x["batch"])),
                            esc(&short(s(&x["batch"])))
                        ),
                        i(&x["version"]).to_string(),
                        format!("<code>{}…</code>", esc(&dg.chars().take(12).collect::<String>())),
                    ]
                })
                .collect()
        })
        .unwrap_or_default();
    let n = i(&d["page"]);
    format!(
        "<p class=\"lede\">Every approval, rejection and replacement in your domains, newest first. {total} decisions so far. Recommendations are on the page of each batch.</p>\
         <section class=\"card\" aria-label=\"Decisions\">{t}{p}</section>",
        total = i(&d["total"]),
        t = table(
            "Decisions, newest first",
            &["When", "Decision", "Decided by", "Batch reference", "Version", &term("digest", "Fingerprint (start)")],
            rows,
            "No decision has been taken yet."
        ),
        p = pager("/log", n, i(&d["pages"]))
    )
}

pub fn glossary() -> String {
    let items: String = labels::TERMS
        .iter()
        .map(|t| format!("<dt id=\"{}\">{}</dt><dd>{}</dd>", t.key, esc(t.name), esc(t.text)))
        .collect();
    format!("<p class=\"lede\">The words on these pages, in plain language.</p><section class=\"card\"><dl class=\"terms\">{items}</dl></section>")
}

#[cfg(test)]
mod name_tests {
    use super::{demo_name, person};
    use serde_json::json;

    #[test]
    fn a_name_shows_before_the_code() {
        let x = json!({"identity": "emp-1a2b3c4d", "name": "Sample Person 0017"});
        assert_eq!(person(&x), "Sample Person 0017 (emp-1a2b3c4d)");
    }

    #[test]
    fn no_name_in_the_evidence_shows_the_code_only() {
        assert_eq!(person(&json!({"identity": "emp-1a2b3c4d"})), "emp-1a2b3c4d");
        assert_eq!(
            person(&json!({"identity": "emp-1a2b3c4d", "name": null})),
            "emp-1a2b3c4d"
        );
    }

    #[test]
    fn a_bad_name_is_dropped_and_never_reaches_the_page() {
        let long = "x".repeat(41);
        for bad in [
            "",
            "<script>alert(1)</script>",
            "A&B",
            "Line\nbreak",
            "Tab\there",
            long.as_str(),
        ] {
            assert!(demo_name(&json!(bad)).is_none(), "{bad:?}");
            assert_eq!(person(&json!({"identity": "emp-1", "name": bad})), "emp-1", "{bad:?}");
        }
        assert!(demo_name(&json!(7)).is_none());
        assert_eq!(demo_name(&json!("O'Neil-Sample Jr.")), Some("O'Neil-Sample Jr."));
    }
}

#[cfg(test)]
mod change_tests {
    use super::detail;
    use serde_json::json;

    fn page(changes: serde_json::Value, hold: bool) -> String {
        let d = json!({"id": "b1", "state": "held", "version": 3, "digest": "d".repeat(64), "page": 1,
            "actions": [], "history": [],
            "assessment": {"id": 7, "score": 4.2, "threshold": 3.0, "budget": 0.01, "hold": hold,
                "observed": [], "reasons": [], "plans": [], "changes_total": 2, "changes": changes,
                "uncertainty": {"history_days": 540, "calibration_days": 150, "abstain": false, "note": "n"},
                "impact": {"effects_total": 0, "privileged_grants": 0, "role_changes": 0, "effects": []}}});
        detail(&d, 1, "csrf")
    }

    #[test]
    fn old_and_new_values_show_and_a_row_without_values_still_renders() {
        let h = page(
            json!([
            {"identity": "emp-1", "fields": ["title"], "values": [{"field": "title", "old": "A", "new": "B"}]},
            {"identity": "emp-2", "fields": ["added"]}]),
            true,
        );
        assert!(h.contains("Job title: A to B"), "{h}");
        assert!(h.contains("emp-2") && h.contains("Added"));
    }

    #[test]
    fn the_score_has_no_scale_and_the_wording_follows_the_recommendation() {
        let yes = page(json!([]), true);
        assert!(!yes.contains("out of 1") && yes.contains("The detector recommends a hold."));
        let no = page(json!([]), false);
        assert!(no.contains("does not recommend a hold") && no.contains("still waits for a person"));
    }

    #[test]
    fn the_score_is_a_rank_and_impact_has_its_own_column() {
        let h = page(json!([]), true);
        assert!(h.contains("rank against this tenant's own history"), "{h}");
        assert!(h.contains("not a probability") && h.contains("Access impact"), "{h}");
        assert!(h.contains("no single reason found"), "{h}");
        assert!(crate::labels::TERMS.iter().any(|t| t.key == "score"
            && t.text.contains("rank against this tenant's own history")
            && !t.text.contains("0 to 1")));
    }

    #[test]
    fn a_capped_list_states_the_true_total() {
        let q = super::ListQ {
            q: String::new(),
            status: String::new(),
            page: 1,
            state: "held".into(),
            sort: "sealed".into(),
            desc: false,
        };
        let h = super::list(&[], &q, 0, 1000, &[], Some(1500), "");
        assert!(h.contains("first 1000 of 1500 batches"), "{h}");
        assert!(!super::list(&[], &q, 0, 3, &[], None, "").contains("Only part of the list"));
    }
}
