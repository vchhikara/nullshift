//! Colors for the light and dark scheme, and the style sheet built from them.
//! The tests compute the WCAG 2.x contrast ratio of every text and background pair.

pub struct Palette {
    pub bg: &'static str,
    pub card: &'static str,
    pub raised: &'static str,
    pub ink: &'static str,
    pub mute: &'static str,
    pub line: &'static str,
    pub link: &'static str,
    pub focus: &'static str,
    pub btn: &'static str,
    pub btn_hover: &'static str,
    pub btn_go: &'static str,
    pub danger: &'static str,
    pub ok_bg: &'static str,
    pub bad_bg: &'static str,
    pub warn_bg: &'static str,
    pub info_bg: &'static str,
    pub n_bg: &'static str,
    pub sel_bg: &'static str,
    pub sel_fg: &'static str,
    pub on_state: &'static str,
    pub btn_danger: &'static str,
    pub glass: &'static str,
    pub hover: &'static str,
    pub edge: &'static str,
    pub shadow: &'static str,
}

pub const LIGHT: Palette = Palette {
    bg: "#f5f5f7",
    card: "#ffffff",
    raised: "#ffffff",
    ink: "#1d1d1f",
    mute: "#6e6e73",
    line: "#d2d2d7",
    link: "#0066cc",
    focus: "#0071e3",
    btn: "#0066cc",
    btn_hover: "#0058b0",
    btn_go: "#34c759",
    danger: "#b3202a",
    ok_bg: "#34c759",
    bad_bg: "#ff6961",
    warn_bg: "#ffcc00",
    info_bg: "#8fd0ff",
    n_bg: "#d1d1d6",
    sel_bg: "#e3effc",
    sel_fg: "#0a4f9e",
    on_state: "#1d1d1f",
    btn_danger: "#ff6961",
    glass: "rgba(255,255,255,.72)",
    hover: "rgba(0,0,0,.05)",
    edge: "rgba(0,0,0,.08)",
    shadow: "rgba(0,0,0,.07)",
};

pub const DARK: Palette = Palette {
    bg: "#000000",
    card: "#1c1c1e",
    raised: "#2c2c2e",
    ink: "#f5f5f7",
    mute: "#a1a1a6",
    line: "#48484a",
    link: "#64b5ff",
    focus: "#64b5ff",
    btn: "#0a6bd6",
    btn_hover: "#0858b8",
    btn_go: "#30d158",
    danger: "#ff9a95",
    ok_bg: "#30d158",
    bad_bg: "#ff6961",
    warn_bg: "#ffd60a",
    info_bg: "#64d2ff",
    n_bg: "#8e8e93",
    sel_bg: "#0f2a4a",
    sel_fg: "#8ec5ff",
    on_state: "#1d1d1f",
    btn_danger: "#ff6961",
    glass: "rgba(28,28,30,.72)",
    hover: "rgba(255,255,255,.08)",
    edge: "rgba(255,255,255,.12)",
    shadow: "rgba(0,0,0,.5)",
};

fn vars(p: &Palette) -> String {
    format!(
        "--bg:{};--card:{};--raised:{};--ink:{};--mute:{};--line:{};--link:{};--focus:{};--btn:{};--btnh:{};--go:{};--danger:{};\
         --okbg:{};--badbg:{};--warnbg:{};--infobg:{};--nbg:{};--selbg:{};--selfg:{};--onstate:{};--dbtn:{};\
         --glass:{};--hover:{};--edge:{};--sh:{}",
        p.bg,
        p.card,
        p.raised,
        p.ink,
        p.mute,
        p.line,
        p.link,
        p.focus,
        p.btn,
        p.btn_hover,
        p.btn_go,
        p.danger,
        p.ok_bg,
        p.bad_bg,
        p.warn_bg,
        p.info_bg,
        p.n_bg,
        p.sel_bg,
        p.sel_fg,
        p.on_state,
        p.btn_danger,
        p.glass,
        p.hover,
        p.edge,
        p.shadow
    )
}

/// The logo mark as a data URI, so the pages need no extra file and the CSP allows only `data:` images.
pub fn logo_data() -> String {
    use base64::Engine;
    format!(
        "data:image/png;base64,{}",
        base64::engine::general_purpose::STANDARD.encode(include_bytes!("logo.png"))
    )
}

/// The system setting decides until a person taps the theme icon. The icon stores `light` or `dark`
/// in the browser as the `data-theme` attribute (see `THEME_SCRIPT`), which then wins over the system.
pub fn css() -> String {
    let (l, d) = (vars(&LIGHT), vars(&DARK));
    format!(
        ":root{{color-scheme:light dark;{l}}}\
         @media(prefers-color-scheme:dark){{:root:not([data-theme=light]){{{d}}}}}\
         :root[data-theme=dark]{{color-scheme:dark;{d}}}:root[data-theme=light]{{color-scheme:light}}{}\
         .logo{{background-image:url({})}}",
        include_str!("style.css"),
        logo_data()
    )
}

#[cfg(test)]
fn channel(h: &str, i: usize) -> f64 {
    let v = u8::from_str_radix(&h[1 + 2 * i..3 + 2 * i], 16).unwrap() as f64 / 255.0;
    if v <= 0.03928 {
        v / 12.92
    } else {
        ((v + 0.055) / 1.055).powf(2.4)
    }
}

#[cfg(test)]
pub fn contrast(a: &str, b: &str) -> f64 {
    let lum = |h: &str| 0.2126 * channel(h, 0) + 0.7152 * channel(h, 1) + 0.0722 * channel(h, 2);
    let (x, y) = (lum(a), lum(b));
    (x.max(y) + 0.05) / (x.min(y) + 0.05)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_text_pair_reaches_wcag_aa() {
        for (name, p) in [("light", &LIGHT), ("dark", &DARK)] {
            let pairs = [
                ("ink on page", p.ink, p.bg, 4.5),
                ("ink on card", p.ink, p.card, 4.5),
                ("ink on raised", p.ink, p.raised, 4.5),
                ("muted on page", p.mute, p.bg, 4.5),
                ("muted on card", p.mute, p.card, 4.5),
                ("link on page", p.link, p.bg, 4.5),
                ("link on card", p.link, p.card, 4.5),
                ("white on button", "#ffffff", p.btn, 4.5),
                ("white on button hover", "#ffffff", p.btn_hover, 4.5),
                ("ink on approve button", p.on_state, p.btn_go, 4.5),
                ("ink on reject button", p.on_state, p.btn_danger, 4.5),
                ("reject text on card", p.danger, p.card, 4.5),
                ("approved chip", p.on_state, p.ok_bg, 4.5),
                ("rejected chip", p.on_state, p.bad_bg, 4.5),
                ("held chip", p.on_state, p.warn_bg, 4.5),
                ("informational chip", p.on_state, p.info_bg, 4.5),
                ("neutral chip", p.on_state, p.n_bg, 4.5),
                ("selected menu item", p.sel_fg, p.sel_bg, 4.5),
                // non-text: the focus ring and control borders need 3:1
                ("focus ring on card", p.focus, p.card, 3.0),
                ("focus ring on page", p.focus, p.bg, 3.0),
            ];
            for (what, fg, bg, min) in pairs {
                let c = contrast(fg, bg);
                assert!(c >= min, "{name} {what}: {c:.2} < {min}");
            }
        }
    }

    #[test]
    fn contrast_function_matches_known_values() {
        assert!((contrast("#000000", "#ffffff") - 21.0).abs() < 0.01);
        assert!((contrast("#777777", "#ffffff") - 4.48).abs() < 0.02);
    }
}
