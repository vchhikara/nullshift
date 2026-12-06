//! Colors for the light and dark scheme, and the style sheet built from them.
//! The tests compute the WCAG 2.x contrast ratio of every text and background pair.
//! Brand colors: Blackened Ink #1A1418, Deep Garnet #53263B, Mineral Rose #D9A7B8, Porcelain #F2ECE4, Pewter #A99BA4.
//! State colors keep one meaning each: held #C4AEDB, approved #8FBC91, rejected #CE5969, informational #A9ADCF.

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
    bg: "#F2ECE4",
    card: "#FCF9F5",
    raised: "#FFFFFF",
    ink: "#1A1418",
    mute: "#746670",
    line: "#D9CDD2",
    link: "#773C55",
    focus: "#773C55",
    btn: "#53263B",
    btn_hover: "#773C55",
    btn_go: "#8FBC91",
    danger: "#9E2E40",
    ok_bg: "#8FBC91",
    bad_bg: "#CE5969",
    warn_bg: "#C4AEDB",
    info_bg: "#A9ADCF",
    n_bg: "#D4C7B8",
    sel_bg: "#EAD5DD",
    sel_fg: "#53263B",
    on_state: "#1A1418",
    btn_danger: "#CE5969",
    glass: "rgba(252,249,245,.72)",
    hover: "rgba(26,20,24,.06)",
    edge: "rgba(26,20,24,.10)",
    shadow: "rgba(26,20,24,.06)",
};

pub const DARK: Palette = Palette {
    bg: "#1A1418",
    card: "#251D23",
    raised: "#30252D",
    ink: "#F2ECE4",
    mute: "#A99BA4",
    line: "#493840",
    link: "#D9A7B8",
    focus: "#D9A7B8",
    btn: "#773C55",
    btn_hover: "#8B4A66",
    btn_go: "#8FBC91",
    danger: "#E38292",
    ok_bg: "#8FBC91",
    bad_bg: "#CE5969",
    warn_bg: "#C4AEDB",
    info_bg: "#A9ADCF",
    n_bg: "#D4C7B8",
    sel_bg: "#53263B",
    sel_fg: "#F2ECE4",
    on_state: "#1A1418",
    btn_danger: "#CE5969",
    glass: "rgba(26,20,24,.72)",
    hover: "rgba(242,236,228,.07)",
    edge: "rgba(242,236,228,.12)",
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

/// The system setting decides until a person taps the theme icon. The icon stores `light` or `dark`
/// in the browser as the `data-theme` attribute (see `THEME_SCRIPT`), which then wins over the system.
pub fn css() -> String {
    let (l, d) = (vars(&LIGHT), vars(&DARK));
    format!(
        ":root{{color-scheme:light dark;{l}}}\
         @media(prefers-color-scheme:dark){{:root:not([data-theme=light]){{{d}}}}}\
         :root[data-theme=dark]{{color-scheme:dark;{d}}}:root[data-theme=light]{{color-scheme:light}}{}",
        include_str!("style.css")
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
                ("porcelain on button", "#F2ECE4", p.btn, 4.5),
                ("porcelain on button hover", "#F2ECE4", p.btn_hover, 4.5),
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
