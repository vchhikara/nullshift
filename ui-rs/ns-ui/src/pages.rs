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
    /// Batches that wait for a decision. `None` when the review service did not answer.
    pub held: Option<i64>,
}

/// The only script the UI sends. The CSP names its sha256 hash, so no other script can run.
/// It sets the saved theme before the first paint, stores a tap on the theme icon, and
/// remembers the collapsed menu. The pages work without it, except for the icon and the saved choices.
pub const SCRIPT: &str = "(function(){var d=document.documentElement,K='ns-theme',R='ns-rail';d.classList.add('js');\
try{var t=localStorage.getItem(K);if(t==='light'||t==='dark')d.setAttribute('data-theme',t)}catch(e){}\
addEventListener('DOMContentLoaded',function(){var r=document.getElementById('rail');\
if(r){try{if(localStorage.getItem(R)==='1')r.checked=true}catch(e){}}\
document.addEventListener('click',function(e){var b=e.target.closest('[data-theme-toggle]');\
if(b){var c=d.getAttribute('data-theme'),dark=c?c==='dark':matchMedia('(prefers-color-scheme:dark)').matches,n=dark?'light':'dark';\
d.setAttribute('data-theme',n);try{localStorage.setItem(K,n)}catch(x){}return}\
if(e.target.closest('[data-rail-toggle]')&&r){r.checked=!r.checked;try{localStorage.setItem(R,r.checked?'1':'0')}catch(x){}}});\
document.addEventListener('keydown',function(e){if(e.key==='Escape'){var n=document.getElementById('nav');if(n)n.checked=false}})})})();";

/// The value for `script-src` in the CSP header.
pub fn script_hash() -> String {
    use base64::Engine;
    use sha2::{Digest, Sha256};
    format!(
        "'sha256-{}'",
        base64::engine::general_purpose::STANDARD.encode(Sha256::digest(SCRIPT.as_bytes()))
    )
}

const SVG: &str = "fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\" viewBox=\"0 0 24 24\"";

fn theme_icon() -> String {
    format!(
        "<button type=\"button\" class=\"tt\" data-theme-toggle aria-label=\"Switch colour theme\" title=\"Switch colour theme\">\
         <svg class=\"ic-moon\" {SVG}><path d=\"M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z\"/></svg>\
         <svg class=\"ic-sun\" {SVG}><circle cx=\"12\" cy=\"12\" r=\"4\"/><path d=\"M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4\"/></svg></button>"
    )
}

fn shell(title: &str, head: &str, body: &str, active: &str, me: Option<&Me>) -> String {
    let head_html = format!(
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">\
         <meta name=\"viewport\" content=\"width=device-width,initial-scale=1,viewport-fit=cover\">\
         <meta name=\"theme-color\" media=\"(prefers-color-scheme:light)\" content=\"#f5f5f7\">\
         <meta name=\"theme-color\" media=\"(prefers-color-scheme:dark)\" content=\"#000000\">\
         <meta name=\"color-scheme\" content=\"light dark\">\
         <title>{t} - NullShift review</title><link rel=\"icon\" href=\"{logo}\"><style>{css}</style><script>{script}</script></head><body>\
         <a class=\"skip\" href=\"#main\">Skip to main content</a>",
        t = esc(title),
        css = crate::theme::css(),
        logo = crate::theme::logo_data(),
        script = SCRIPT
    );
    let Some(m) = me else {
        return format!(
            "{head_html}<div class=\"plainpage\"><div class=\"bar\"><span class=\"brandname\"><span class=\"logo\" role=\"img\" aria-label=\"NullShift logo\"></span><b>NullShift</b></span>{icon}</div>\
             <main id=\"main\" tabindex=\"-1\">{head}{body}</main></div></body></html>",
            icon = theme_icon()
        );
    };
    let cur = |k: &str| if k == active { " aria-current=\"page\"" } else { "" };
    let ic = |p: &str| format!("<svg {SVG}>{p}</svg>");
    let nav = [
        (
            "home",
            "/home",
            "Home",
            ic("<path d=\"M3 11l9-8 9 8\"/><path d=\"M5 10v10h14V10\"/>"),
        ),
        (
            "batches",
            "/batches",
            "Batches",
            ic("<path d=\"M3 7l9-4 9 4-9 4z\"/><path d=\"M3 12l9 4 9-4\"/><path d=\"M3 17l9 4 9-4\"/>"),
        ),
        (
            "log",
            "/log",
            "Decision log",
            ic("<circle cx=\"12\" cy=\"12\" r=\"9\"/><path d=\"M12 7v5l3 2\"/>"),
        ),
        (
            "glossary",
            "/glossary",
            "Glossary",
            ic("<path d=\"M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H19a1 1 0 0 1 1 1v18a1 1 0 0 1-1 1H6.5a1 1 0 0 1 0-5H20\"/>"),
        ),
        (
            "account",
            "/account",
            "Account and help",
            ic("<circle cx=\"12\" cy=\"8\" r=\"4\"/><path d=\"M4 21c0-4 4-6 8-6s8 2 8 6\"/>"),
        ),
    ]
    .iter()
    .map(|(k, href, label, icon)| {
        format!(
            "<a class=\"nav\" href=\"{href}\"{}>{icon}<span>{label}</span>{badge}</a>",
            cur(k),
            badge = match (*k, m.held) {
                ("batches", Some(n)) if n > 0 => format!("<b class=\"badge\" aria-label=\"{n} waiting\">{n}</b>"),
                _ => String::new(),
            }
        )
    })
    .collect::<String>();
    let roles = if m.roles.is_empty() {
        String::new()
    } else {
        esc(m.roles)
    };
    let left = if m.minutes <= 1 {
        "Less than a minute left.".to_string()
    } else {
        format!("{} minutes left.", m.minutes)
    };
    let initial = m
        .name
        .chars()
        .next()
        .map(|c| c.to_uppercase().to_string())
        .unwrap_or_else(|| "?".into());
    let signout = format!(
        "<form method=\"post\" action=\"/logout\"><input type=\"hidden\" name=\"csrf\" value=\"{}\">\
         <button class=\"quiet\" type=\"submit\">Sign out</button></form>",
        esc(m.csrf)
    );
    format!(
        "{head_html}\
         <input type=\"checkbox\" id=\"nav\" class=\"ctl\" aria-label=\"Open the menu\">\
         <input type=\"checkbox\" id=\"rail\" tabindex=\"-1\" aria-hidden=\"true\">\
         <aside class=\"side\" aria-label=\"Menu\"><div class=\"brand\"><span class=\"brandname\"><span class=\"logo\" role=\"img\" aria-label=\"NullShift logo\"></span><b>NullShift</b></span>\
         <button type=\"button\" class=\"icon railbtn\" data-rail-toggle aria-label=\"Collapse or expand the menu\">\
         <svg class=\"chev\" {SVG}><path d=\"M15 6l-6 6 6 6\"/></svg></button></div>\
         <nav aria-label=\"Primary\">{nav}</nav>\
         <div class=\"dr-user\"><div style=\"display:flex;gap:12px;align-items:center\"><span class=\"av\">{initial}</span>\
         <div><b>{name}</b><br><span class=\"mute\">{roles} {left}</span></div></div>{signout}</div></aside>\
         <label class=\"scrim\" for=\"nav\"></label>\
         <header class=\"top\"><span class=\"icon navlbl\" aria-hidden=\"true\"><svg {SVG}><path d=\"M4 7h16M4 12h16M4 17h16\"/></svg></span>\
         <span class=\"brandname\"><span class=\"logo\" role=\"img\" aria-label=\"NullShift logo\"></span><b>NullShift</b></span>{icon}<span class=\"av\" aria-hidden=\"true\">{initial}</span></header>\
         <main id=\"main\" class=\"main\" tabindex=\"-1\"><div class=\"wrap\">\
         <div class=\"user\">{icon}<div class=\"ucard\"><span class=\"av\">{initial}</span>\
         <div><b>{name}</b><small>{roles}</small></div><span class=\"sep\"></span>\
         <div><small>{left}</small>{signout}</div></div></div>\
         {head}{body}</div></main></body></html>",
        name = esc(m.name),
        icon = theme_icon()
    )
}

/// A normal page: the title is the heading.
pub fn page(title: &str, body: &str, active: &str, me: Option<&Me>) -> String {
    shell(
        title,
        &format!("<div class=\"head\"><h1>{}</h1></div>", esc(title)),
        body,
        active,
        me,
    )
}

/// A page whose title carries a state chip and a link back to the list.
pub fn page_chip(title: &str, chip: &str, back: &str, body: &str, active: &str, me: Option<&Me>) -> String {
    shell(
        title,
        &format!(
            "<div class=\"head\"><h1>{}</h1>{chip}<span style=\"flex:1\"></span>{back}</div>",
            esc(title)
        ),
        body,
        active,
        me,
    )
}

/// A page whose body brings its own heading, such as a message card.
pub fn page_bare(title: &str, body: &str, active: &str, me: Option<&Me>) -> String {
    shell(title, "", body, active, me)
}

/// A message card with a headline and buttons. `kind` is "stop", "good" or "". `buttons` is trusted HTML.
pub fn notice(kind: &str, headline: &str, buttons: &str) -> String {
    notice_d(kind, headline, "", buttons)
}

/// Like `notice`, with one plain sentence under the headline. `detail` is plain text.
pub fn notice_d(kind: &str, headline: &str, detail: &str, buttons: &str) -> String {
    let d = if detail.is_empty() {
        String::new()
    } else {
        format!("<p>{}</p>", esc(detail))
    };
    format!(
        "<section class=\"card notice\" role=\"{}\"><h1>{}</h1>{d}<div class=\"btns\">{buttons}</div></section>",
        if kind == "stop" { "alert" } else { "status" },
        esc(headline)
    )
}

/// A note inside a page. `kind` is "", "stop" or "good". `body` is trusted HTML built by the caller.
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
                "<tr><th scope=\"row\" data-l=\"Batch reference\"><a href=\"/batches/{id}\">{short}</a></th>\
                 <td data-l=\"State\"><span class=\"chip{tone}\">{state}</span></td><td class=\"n\" data-l=\"Version\">{v}</td><td class=\"nw\" data-l=\"Sealed at\">{sealed}</td>\
                 <td class=\"n\" data-l=\"Employee records\">{rows}</td><td class=\"n\" data-l=\"Blocking problems\">{b}</td><td data-l=\"Size and check\"><span class=\"chip{size_tone}\">{label}</span></td></tr>",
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
         <section class=\"card\" aria-label=\"Batches\"><div class=\"scroll\" tabindex=\"0\" role=\"region\" aria-label=\"Batch table\">\
         <table class=\"stack\"><caption class=\"vh\">Batches. Select a column title to sort.</caption><thead><tr>\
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
    let plain = |c: &str| {
        let mut out = String::new();
        let mut in_tag = false;
        for ch in c.chars() {
            match ch {
                '<' => in_tag = true,
                '>' => in_tag = false,
                _ if !in_tag => out.push(ch),
                _ => {}
            }
        }
        out.replace('"', "&quot;")
    };
    let b: String = rows
        .iter()
        .map(|r| {
            let cells: String = r
                .iter()
                .enumerate()
                .map(|(k, c)| {
                    let l = plain(head.get(k).copied().unwrap_or(""));
                    if k == 0 {
                        format!("<th scope=\"row\" data-l=\"{l}\">{c}</th>")
                    } else {
                        format!("<td data-l=\"{l}\">{c}</td>")
                    }
                })
                .collect();
            format!("<tr>{cells}</tr>")
        })
        .collect();
    format!(
        "<div class=\"scroll\" tabindex=\"0\" role=\"region\" aria-label=\"{cap}\"><table class=\"stack\"><caption class=\"vh\">{cap}</caption><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>",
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
        "<section class=\"card\" aria-labelledby=\"s1\"><h2 id=\"s1\">About this batch</h2><div class=\"facts\">\
         <div><b>{ver}</b><span>{vt}</span></div><div><b>{ref}</b><span>Batch reference</span></div>\
         <div><b>{asid}</b><span>{asl} number</span></div></div>\
         <p>{dt}. The decision you take applies only to this fingerprint and this version.</p><code class=\"digest\">{dig}</code></section>",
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
         <div class=\"scroll\"><table class=\"stack facts-table\"><caption class=\"vh\">Rank and impact are two separate measures</caption><thead><tr><th scope=\"col\">{sc} (Rank against this tenant's own history)</th><th scope=\"col\">Access impact (a separate measure)</th></tr></thead>\
         <tbody><tr><td>{score:.3} (hold threshold {thr:.3}, hold {bud} {budv}). It is a rank, not a probability.</td><td>{ie} changes to access, {ig} privileged grants, {ir} role changes</td></tr></tbody></table></div>\
         <p>{verdict} The detector can never release a batch.</p></section>\
         <section class=\"card\" aria-labelledby=\"s4\"><h2 id=\"s4\">How sure the system is</h2><p>It learned from {hd} days of history and checked itself on {cd} more days. The score ranks this batch against those calibration days. It is a rank, not a probability.{abstain}</p></section>\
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
                "<form class=\"act\" method=\"post\" action=\"/batches/{id}/{n}\">{hidden}<button class=\"{class}\" type=\"submit\">{v}</button></form>",
                n = esc(x),
                v = labels::action_verb(x)
            )
        })
        .collect();
    format!(
        "<section class=\"card\" id=\"decision\" aria-labelledby=\"s8\"><h2 id=\"s8\">Decision</h2>\
         <div class=\"btns\">{btn}</div></section>\
         <div class=\"stickbar\" role=\"group\" aria-label=\"Decision\">{btn}</div>"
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
        "<section class=\"card\" aria-labelledby=\"c1\"><h2 id=\"c1\">{what}?</h2><p>{effect}</p>\
         <p class=\"mute\">Check the exact payload below. The server refuses the decision if any value changed since you opened the batch.</p>\
         <dl class=\"payload\"><div class=\"kv\"><dt>Batch reference</dt><dd>{short}</dd></div><div class=\"kv\"><dt>{vt}</dt><dd>{version}</dd></div>\
         <div class=\"kv\"><dt>{dt}</dt><dd><code>{digest}</code></dd></div><div class=\"kv\"><dt>{at}</dt><dd>number {assessment}</dd></div></dl>\
         <form method=\"post\" action=\"/batches/{id}/{action}\"><input type=\"hidden\" name=\"csrf\" value=\"{csrf}\">\
         <input type=\"hidden\" name=\"version\" value=\"{version}\"><input type=\"hidden\" name=\"digest\" value=\"{digest}\">\
         <input type=\"hidden\" name=\"assessment\" value=\"{assessment}\"><input type=\"hidden\" name=\"confirmed\" value=\"yes\">\
         <div class=\"btns\"><a class=\"btn ghost\" href=\"/batches/{id}\" autofocus>Cancel</a>\
         <button type=\"submit\" class=\"{class}\">{verb}</button></div></form></section>",
        short = esc(&short(&id)),
        vt = "Version",
        dt = "Content fingerprint (digest)",
        at = "Assessment",
        digest = esc(digest),
        csrf = esc(csrf),
        class = match action { "approve" => "go", "reject" => "danger", _ => "" },
        verb = labels::action_verb(action)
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
        "<div class=\"tiles\"><div class=\"tile\"><span>Decisions taken</span><b>{total}</b></div>\
         <div class=\"tile\"><span>Approved</span><b>{ok}</b></div>\
         <div class=\"tile\"><span>Rejected</span><b>{no}</b></div></div>\
         <section class=\"card\" aria-label=\"Decisions\">{t}{p}</section>",
        total = i(&d["total"]),
        ok = i(&d["counts"]["approve"]),
        no = i(&d["counts"]["reject"]),
        t = table(
            "Decisions, newest first",
            &[
                "When",
                "Decision",
                "Decided by",
                "Batch reference",
                "Version",
                &term("digest", "Fingerprint (start)")
            ],
            rows,
            "No decision has been taken yet."
        ),
        p = pager("/log", n, i(&d["pages"]))
    )
}

/// The Home page: welcome, live counts, a short guide and the rules.
/// `held` and `decided` are `None` when the review service did not answer.
pub fn home(me: &Me, held: Option<i64>, decided: Option<i64>, recent: &[Value]) -> String {
    let count = |v: Option<i64>| v.map(|n| n.to_string()).unwrap_or_else(|| "–".into());
    let role = if me.roles.is_empty() {
        String::new()
    } else {
        format!("<span class=\"chip info\">{}</span>", esc(me.roles))
    };
    let recent_rows: String = recent
        .iter()
        .take(5)
        .map(|x| {
            let v = s(&x["verdict"]);
            let tone = match v {
                "approve" | "approved" => "",
                "reject" | "rejected" => " bad",
                _ => " neutral",
            };
            format!(
                "<li><span class=\"chip{tone}\">{}</span><a href=\"/batches/{}\">Batch {}</a><span>{}</span></li>",
                esc(&labels::verdict(v)),
                esc(s(&x["batch"])),
                esc(&short(s(&x["batch"]))),
                esc(s(&x["at"]))
            )
        })
        .collect();
    let recent_html = if recent_rows.is_empty() {
        "<p class=\"mute\">No decision has been taken yet.</p>".to_string()
    } else {
        format!(
            "<ul class=\"recent\">{recent_rows}</ul><a class=\"blink\" href=\"/log\">Open the full decision log</a>"
        )
    };
    format!(
        "<section class=\"card\"><div class=\"hero\"><h1>Welcome, {name}.</h1>{role}\
         <div class=\"btns\"><a class=\"btn\" href=\"/batches\">Review held batches</a><a class=\"btn ghost\" href=\"/log\">Decision log</a></div></div></section>\
         <div class=\"tiles\">\
         <a class=\"tile\" href=\"/batches\"><span>Batches waiting</span><b>{held}</b></a>\
         <a class=\"tile\" href=\"/log\"><span>Decisions taken</span><b>{decided}</b></a>\
         <div class=\"tile\"><span>Session ends in</span><b>{mins} min</b></div></div>\
         <section class=\"card\" aria-labelledby=\"how\"><h2 id=\"how\">How a review works</h2>\
         <ol class=\"steps\">\
         <li><b>Open a batch</b><span>Pick a held batch from the list.</span></li>\
         <li><b>Read the evidence</b><span>Check the summary, the counts and the changes to access.</span></li>\
         <li><b>Recommend or reject</b><span>A reviewer recommends approval. Rejecting stops the batch.</span></li>\
         <li><b>Approve</b><span>A different person with the approver role approves. Only then is the batch released.</span></li></ol></section>\
         <div class=\"two\"><section class=\"card\" aria-labelledby=\"rules\"><h2 id=\"rules\">Rules</h2><ul class=\"plain\">\
         <li>No batch is released without the two-person decision.</li>\
         <li>A timeout, an error or a missing answer never releases a batch.</li>\
         <li>A stale page cannot decide. The server refuses it and changes nothing.</li>\
         <li>People show as employee codes. Demo names are invented.</li></ul></section>\
         <section class=\"card\" aria-labelledby=\"rec\"><h2 id=\"rec\">Latest decisions</h2>{recent_html}</section></div>\
         <section class=\"card\" style=\"display:flex;flex-wrap:wrap;align-items:center;gap:8px 16px\"><b>Need help?</b><a class=\"blink\" href=\"/glossary\">Open the glossary</a></section>",
        name = esc(me.name),
        held = count(held),
        decided = count(decided),
        mins = me.minutes,
    )
}

/// The Account page: who is signed in, how long the session lasts and what each role may do.
pub fn account(me: &Me) -> String {
    let roles = if me.roles.is_empty() {
        "no review role".to_string()
    } else {
        esc(me.roles)
    };
    format!(
        "<section class=\"card\" aria-labelledby=\"who\"><h2 id=\"who\">Signed in</h2>\
         <dl class=\"kv\"><dt>Name</dt><dd>{name}</dd><dt>Roles</dt><dd>{roles}</dd>\
         <dt>Session ends in</dt><dd>{mins} minutes</dd></dl>\
         <p class=\"mute\">A session lasts at most 15 minutes. After that you sign in again. Nothing is saved until you confirm a decision.</p></section>\
         <section class=\"card\" aria-labelledby=\"may\"><h2 id=\"may\">What each role may do</h2><ul class=\"plain\">\
         <li>A reviewer reads a batch and recommends approval or rejection.</li>\
         <li>An approver approves or rejects. A different person with the approver role must approve after a recommendation.</li>\
         <li>Nobody releases a batch alone. A batch is released only after two different people decide.</li></ul></section>\
         <section class=\"card\" aria-labelledby=\"help\"><h2 id=\"help\">Help</h2>\
         <p>Terms such as fingerprint and rank are explained in the glossary.</p>\
         <div class=\"btns\"><a class=\"btn ghost\" href=\"/glossary\">Open the glossary</a>\
         <form method=\"post\" action=\"/logout\"><input type=\"hidden\" name=\"csrf\" value=\"{csrf}\"><button class=\"btn ghost\" type=\"submit\">Sign out</button></form></div></section>",
        name = esc(me.name),
        mins = me.minutes,
        csrf = esc(me.csrf),
    )
}

/// The Glossary page: every term as its own card, with a row of links to jump to one.
pub fn glossary() -> String {
    let toc: String = labels::TERMS
        .iter()
        .map(|t| format!("<a href=\"#{}\">{}</a>", t.key, esc(t.name)))
        .collect();
    let items: String = labels::TERMS
        .iter()
        .map(|t| {
            format!(
                "<div class=\"term\" id=\"{}\"><dt>{}</dt><dd>{}</dd></div>",
                t.key,
                esc(t.name),
                esc(t.text)
            )
        })
        .collect();
    format!("<nav class=\"toc\" aria-label=\"Glossary terms\">{toc}</nav><dl class=\"gloss\">{items}</dl>")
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
        assert!(h.contains("Rank against this tenant's own history"), "{h}");
        assert!(
            h.contains("not a probability") && h.contains("Access impact") && !h.contains("out of 1"),
            "{h}"
        );
        assert!(h.contains("no single reason found"), "{h}");
        assert!(crate::labels::TERMS.iter().any(|t| t.key == "score"
            && t.text.contains("rank against this tenant's own history")
            && t.text.contains("not a probability")
            && !t.text.contains("0 to 1")));
    }

    #[test]
    fn router_check_names_never_reach_the_page() {
        let d = json!({"id": "b1", "state": "held", "version": 3, "digest": "d".repeat(64), "page": 1,
            "actions": [], "history": [],
            "assessment": {"id": 7, "score": 4.2, "threshold": 3.0, "budget": 0.01, "hold": true,
                "observed": [], "reasons": [], "plans": [], "changes_total": 0, "changes": [],
                "checks": ["secret_check_name"], "router_fired": ["secret_check_name"], "warnings": ["secret_check_name"],
                "uncertainty": {"history_days": 1, "calibration_days": 1, "abstain": false, "note": "n"},
                "impact": {"effects_total": 0, "privileged_grants": 0, "role_changes": 0, "effects": []}}});
        let h = detail(&d, 1, "csrf");
        assert!(!h.contains("secret_check_name") && !h.contains("router"), "{h}");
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
