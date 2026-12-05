//! Plain-language names for every raw name the API returns, and the glossary.
//! An unknown name falls back to a readable form of itself, so a new field never shows as code.

fn humanize(k: &str) -> String {
    let t = k
        .strip_prefix("n_")
        .map(|r| format!("number of {r}"))
        .unwrap_or_else(|| k.to_string());
    let t = t.replace('_', " ");
    let mut c = t.chars();
    c.next()
        .map(|f| f.to_uppercase().collect::<String>() + c.as_str())
        .unwrap_or_default()
}

pub fn measure(k: &str) -> String {
    match k {
        "n_add" => "New people added",
        "n_rem" => "People removed",
        "n_chg" | "n_changes" => "People whose records changed",
        "n_dept" | "n_dept_moves" => "Department changes",
        "n_title" => "Job title changes",
        "n_mgr" => "Manager changes",
        "n_status" => "Employment status changes",
        "n_priv" => "Privileged access changes",
        "n_cross_mgr" => "Moves to a manager in another group",
        "n_cycle" => "Reporting loops (A reports to B, B to A)",
        "n_orphan" => "People left without a manager",
        "n_rare_dept" => "Departments rarely seen before",
        "n_rare_title" => "Job titles rarely seen before",
        "n_unseen" => "Values never seen before",
        "n_fam_mis" => "Job titles that do not fit the department",
        "n_pol_viol" => "Policy rule violations",
        other => return humanize(other),
    }
    .into()
}

pub fn field(k: &str) -> String {
    match k {
        "id" => "Employee",
        "status" => "Employment status",
        "manager_id" => "Manager",
        "department" => "Department",
        "title" => "Job title",
        "privileged" => "Privileged access",
        other => return humanize(other),
    }
    .into()
}

pub fn action(k: &str) -> String {
    match k {
        "update" => "Change existing access",
        "add" | "create" | "grant" => "Give new access",
        "remove" | "delete" | "revoke" | "disable" => "Remove access",
        other => return humanize(other),
    }
    .into()
}

pub fn event(k: &str) -> String {
    match k {
        "review_recommend" => "Recommended for approval",
        "decision_approve" => "Approved",
        "decision_reject" => "Rejected",
        "decision_supersede" => "Replaced by a newer batch",
        "approve" => "Approval written to the audit log",
        "reject" => "Rejection written to the audit log",
        other => return humanize(other),
    }
    .into()
}

pub fn verdict(k: &str) -> String {
    match k {
        "approve" => "Approved",
        "reject" => "Rejected",
        "supersede" => "Replaced by a newer batch",
        other => return humanize(other),
    }
    .into()
}

pub fn state(k: &str) -> String {
    match k {
        "held" => "Waiting for a decision",
        "approved" => "Approved, not yet delivered",
        "rejected" => "Rejected",
        "superseded" => "Replaced by a newer batch",
        "publishing" => "Being delivered",
        "reconciled" => "Delivered and checked",
        "uncertain" => "Delivery result unclear",
        "manual_recovery" => "Needs manual recovery",
        "receiving" | "sealed" | "assessing" => "Being prepared",
        other => return humanize(other),
    }
    .into()
}

/// Chip color class for a state.
pub fn state_tone(k: &str) -> &'static str {
    match k {
        "held" | "receiving" | "sealed" | "assessing" => " warn",
        "rejected" | "uncertain" | "manual_recovery" => " bad",
        _ => "",
    }
}

pub fn action_verb(a: &str) -> &'static str {
    match a {
        "recommend" => "Recommend approval",
        "approve" => "Approve",
        "reject" => "Reject",
        _ => "Decide",
    }
}

/// Noun for the result page: "Approval recorded".
pub fn action_done(a: &str) -> &'static str {
    match a {
        "recommend" => "Recommendation",
        "approve" => "Approval",
        "reject" => "Rejection",
        _ => "Decision",
    }
}

pub struct Term {
    pub key: &'static str,
    pub name: &'static str,
    pub text: &'static str,
}

pub const TERMS: &[Term] = &[
    Term { key: "batch", name: "Batch", text: "One delivery of HR changes (people added, removed or changed) that waits to be sent to the identity system. Nothing in a batch takes effect until a person approves it." },
    Term { key: "held", name: "Held", text: "The detector or a rule stopped the batch before any change reached the identity system. It waits for a person. A held batch is never released by a timeout, an error or a missing answer." },
    Term { key: "digest", name: "Digest (content fingerprint)", text: "A 64-character code computed from the exact contents of the batch. If one record changes, the code changes. Your decision applies only to the fingerprint you see on the page, so nobody can swap the contents after you decide." },
    Term { key: "version", name: "Version", text: "A counter on the batch. It goes up by one each time the batch changes state. A decision applies to one version. If the version has moved since you opened the page, your page is out of date and the server refuses the decision." },
    Term { key: "base-generation", name: "Base generation", text: "The number of approved batches the domain has already taken in. A new batch must start from the current number. If another batch was approved first, this one no longer fits and the server refuses it. The UI never shows the number. The server checks it." },
    Term { key: "domain", name: "Domain (identity domain)", text: "One HR source together with the identity area it feeds, for example one company system. Your sign-in lists the domains you may review. Batches from other domains stay invisible to you." },
    Term { key: "assessment", name: "Assessment", text: "The detector's written report for one batch version: how unusual the changes are, why, and what access they would change. A decision names the assessment it is based on. If the model changes after you open the page, the assessment is out of date and the server refuses the decision." },
    Term { key: "score", name: "Score, threshold and budget", text: "The score is a rank against this tenant's own history. It has no fixed scale. Higher means more unusual compared with that tenant's normal days. It is not a probability. The threshold is the score above which a batch is held. The budget is the share of normal days the detector may hold, for example 0.01 means about 1 day in 100." },
    Term { key: "median", name: "Usual value and highest normal value", text: "The usual value (median) is the middle count on past normal days. The highest normal value (95th percentile) is the count that was reached or beaten on only 5 of 100 past days." },
    Term { key: "effect", name: "Effect on access", text: "One change to someone's access that the identity system would make if the batch is approved, for example changing a role or removing an account." },
    Term { key: "privileged", name: "Privileged access and role changes", text: "Privileged access is access that can change other access or reach sensitive data. A role change moves a person into or out of a group of permissions. Both deserve a closer look." },
    Term { key: "blocking", name: "Blocking problems", text: "A failed integrity check on the batch, for example a missing page or a mismatch between the manifest and the data. A batch with blocking problems cannot be approved." },
    Term { key: "recommend", name: "Recommend, approve, reject", text: "Two people decide. A reviewer recommends approval. A different person with the approver role approves. Rejecting stops the batch. Recommending alone never releases anything." },
    Term { key: "stale", name: "Stale", text: "The page you hold no longer matches the system: the version, the fingerprint, the assessment or the model changed, or someone already decided. The server refuses a stale decision and changes nothing. Open the batch again to see the current state." },
    Term { key: "pseudonym", name: "Employee codes", text: "Employee ids never appear here. A code such as emp-1a2b3c4d stands in for each person. The same person has the same code for you every time, but the code cannot be turned back into an id. Real feeds carry codes only. In the demo, a placeholder name such as \"Sample Person 0017\" may appear before the code. Demo names are invented and belong to nobody." },
    Term { key: "plan", name: "Authorization plan", text: "A record that an approved HR plan covers some of the changes in the batch, with the number of people it covers. An empty list means no plan is on record." },
    Term { key: "session", name: "Session", text: "Your signed-in period. It lasts at most 15 minutes and never longer than your sign-in token. When it ends, sign in again. Nothing you did is lost, because decisions are saved the moment you confirm them." },
];

/// A word that links to its glossary entry. The tooltip is the first sentence of the entry.
pub fn term(key: &str, text: &str) -> String {
    let tip = TERMS
        .iter()
        .find(|t| t.key == key)
        .map(|t| t.text.split(". ").next().unwrap_or(""))
        .unwrap_or("");
    format!(
        "<a class=\"term\" href=\"/glossary#{key}\" title=\"{}\">{}</a>",
        crate::pages::esc(tip),
        text
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn known_and_unknown_names_are_plain() {
        assert_eq!(measure("n_dept_moves"), "Department changes");
        assert_eq!(measure("n_new_thing"), "Number of new thing");
        assert_eq!(field("manager_id"), "Manager");
        assert_eq!(field("cost_center"), "Cost center");
        assert_eq!(event("review_recommend"), "Recommended for approval");
        assert_eq!(state("manual_recovery"), "Needs manual recovery");
    }

    #[test]
    fn no_label_looks_like_code() {
        for k in [
            "n_add",
            "n_rem",
            "n_chg",
            "n_dept",
            "n_title",
            "n_mgr",
            "n_status",
            "n_priv",
            "n_cross_mgr",
            "n_cycle",
            "n_orphan",
            "n_rare_dept",
            "n_rare_title",
            "n_unseen",
            "n_fam_mis",
            "n_pol_viol",
        ] {
            assert!(!measure(k).contains('_') && !measure(k).starts_with("n "), "{k}");
        }
        for k in ["id", "status", "manager_id", "department", "title", "privileged"] {
            assert!(!field(k).contains('_'));
        }
    }

    #[test]
    fn every_glossary_key_is_unique() {
        let mut k: Vec<_> = TERMS.iter().map(|t| t.key).collect();
        k.sort();
        k.dedup();
        assert_eq!(k.len(), TERMS.len());
    }
}
