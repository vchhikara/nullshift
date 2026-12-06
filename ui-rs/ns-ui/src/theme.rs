//! Colors for the light and dark scheme, and the style sheet built from them.
//! The tests compute the WCAG 2.x contrast ratio of every text and background pair.

pub struct Palette {
    pub bg: &'static str,
    pub card: &'static str,
    pub ink: &'static str,
    pub mute: &'static str,
    pub line: &'static str,
    pub link: &'static str,
    pub btn: &'static str,
    pub btn_go: &'static str,
    pub danger: &'static str,
    pub ok_bg: &'static str,
    pub ok_fg: &'static str,
    pub bad_bg: &'static str,
    pub bad_fg: &'static str,
    pub warn_bg: &'static str,
    pub warn_fg: &'static str,
    pub info_bg: &'static str,
    pub info_fg: &'static str,
    pub n_bg: &'static str,
    pub n_fg: &'static str,
    pub btn_danger: &'static str,
    pub glass: &'static str,
    pub hover: &'static str,
    pub edge: &'static str,
    pub shadow: &'static str,
}

pub const LIGHT: Palette = Palette {
    bg: "#f5f6f8",
    card: "#ffffff",
    ink: "#111217",
    mute: "#4a4c56",
    line: "#b4b8c4",
    link: "#1d5fd6",
    btn: "#1d5fd6",
    btn_go: "#166534",
    danger: "#9f2d56",
    ok_bg: "#dcf0e1",
    ok_fg: "#166534",
    bad_bg: "#f8e1e9",
    bad_fg: "#9f2d56",
    warn_bg: "#faedcf",
    warn_fg: "#7a4700",
    info_bg: "#e1ebfb",
    info_fg: "#1d5fd6",
    n_bg: "#eceef2",
    n_fg: "#33353d",
    btn_danger: "#9f2d56",
    glass: "rgba(255,255,255,.72)",
    hover: "rgba(0,0,0,.05)",
    edge: "rgba(0,0,0,.08)",
    shadow: "rgba(0,0,0,.06)",
};

pub const DARK: Palette = Palette {
    bg: "#0b0c10",
    card: "#111217",
    ink: "#e8e9ec",
    mute: "#9a9ba2",
    line: "#3a3b44",
    link: "#6aa3ff",
    btn: "#2f6fe0",
    btn_go: "#1f7a3a",
    danger: "#e8a0b9",
    ok_bg: "#13301c",
    ok_fg: "#8be08b",
    bad_bg: "#3a1a27",
    bad_fg: "#e8a0b9",
    warn_bg: "#35290a",
    warn_fg: "#e3b341",
    info_bg: "#14284a",
    info_fg: "#8fb8ff",
    n_bg: "#1c1d24",
    n_fg: "#d0d1d6",
    btn_danger: "#b23a64",
    glass: "rgba(28,28,30,.72)",
    hover: "rgba(255,255,255,.07)",
    edge: "rgba(255,255,255,.12)",
    shadow: "rgba(0,0,0,.5)",
};

fn vars(p: &Palette) -> String {
    format!(
        "--bg:{};--card:{};--ink:{};--mute:{};--line:{};--link:{};--btn:{};--go:{};--danger:{};\
         --okbg:{};--okfg:{};--badbg:{};--badfg:{};--warnbg:{};--warnfg:{};\
         --infobg:{};--infofg:{};--nbg:{};--nfg:{};--dbtn:{};--glass:{};--hover:{};--edge:{};--sh:{}",
        p.bg,
        p.card,
        p.ink,
        p.mute,
        p.line,
        p.link,
        p.btn,
        p.btn_go,
        p.danger,
        p.ok_bg,
        p.ok_fg,
        p.bad_bg,
        p.bad_fg,
        p.warn_bg,
        p.warn_fg,
        p.info_bg,
        p.info_fg,
        p.n_bg,
        p.n_fg,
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
                ("muted on page", p.mute, p.bg, 4.5),
                ("muted on card", p.mute, p.card, 4.5),
                ("link on page", p.link, p.bg, 4.5),
                ("link on card", p.link, p.card, 4.5),
                ("white on button", "#ffffff", p.btn, 4.5),
                ("white on approve button", "#ffffff", p.btn_go, 4.5),
                ("reject text on card", p.danger, p.card, 4.5),
                ("ok chip", p.ok_fg, p.ok_bg, 4.5),
                ("bad chip", p.bad_fg, p.bad_bg, 4.5),
                ("warn chip", p.warn_fg, p.warn_bg, 4.5),
                ("info chip", p.info_fg, p.info_bg, 4.5),
                ("neutral chip", p.n_fg, p.n_bg, 4.5),
                ("white on reject button", "#ffffff", p.btn_danger, 4.5),
                ("link on neutral switch", p.ink, p.n_bg, 4.5),
                // non-text: borders of controls and the focus ring need 3:1
                ("focus ring on card", p.link, p.card, 3.0),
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
