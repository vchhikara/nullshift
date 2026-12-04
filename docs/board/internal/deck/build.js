// NullShift board deck. Organic theme: flowing lines meet an arch gate. One function per slide.
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const SK = process.env.PPTX_SKILL_DIR;
const { applyTheme } = require(path.join(SK, "scripts/apply_theme.js"));

const REPO = "<repo>";
const OUT = path.join(REPO, "docs/board/NullShift-board-deck.pptx");
const IMG = path.join(REPO, "docs/board/internal/img");
const ART = path.join(__dirname, "art");

const DEEP = "0E2A2B", TEAL = "1F5F5B", JADE = "3E8E7E", MIST = "8FC1B5", PALE = "DDEDE7", LIGHT = "F3F8F6";
const EMBER = "E8A33D", CLAY = "B5472F", CLAYTINT = "F6E4DE", TEXT = "10282A", MUTED = "4C6663", WHITE = "FFFFFF";
const HEAD = "Cambria", BODY = "Calibri";

const THEME = {
  name: "NullShift", headFontFace: HEAD, bodyFontFace: BODY,
  colors: { dk1: TEXT, lt1: WHITE, dk2: DEEP, lt2: LIGHT, accent1: TEAL, accent2: EMBER, accent3: CLAY,
    accent4: JADE, accent5: MUTED, accent6: MIST, hlink: TEAL, folHlink: MUTED },
};

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5 in
pres.theme = { headFontFace: HEAD, bodyFontFace: BODY };
pres.title = "NullShift board briefing";
pres.author = "NullShift";
pres.subject = "Board briefing";
pres.company = "";

pres.defineSlideMaster({
  title: "LIGHT", background: { path: path.join(ART, "light.png") },
  slideNumber: { x: 12.2, y: 7.0, w: 0.6, h: 0.3, fontFace: BODY, fontSize: 11, color: MUTED, align: "right" },
});
pres.defineSlideMaster({ title: "FLOW", background: { path: path.join(ART, "dark-flow.png") } });
pres.defineSlideMaster({ title: "CALM", background: { path: path.join(ART, "dark-calm.png") } });

// helpers: every call builds fresh option objects (pptxgenjs mutates them)
const T = (s, text, o) => s.addText(text, Object.assign({ isTextBox: true, fontFace: BODY, color: TEXT, margin: 0, valign: "top" }, o));
const shadow = () => ({ type: "outer", color: DEEP, opacity: 0.14, blur: 14, offset: 3, angle: 90 });
const card = (s, x, y, w, h, fill, r, o) => s.addShape(pres.ShapeType.roundRect, Object.assign({ x, y, w, h, fill: { color: fill }, line: { color: fill, width: 0 }, rectRadius: r === undefined ? 0.3 : r }, o));
const softCard = (s, x, y, w, h, r) => card(s, x, y, w, h, WHITE, r, { shadow: shadow(), line: { color: "D3E5DF", width: 0.75 } });
const title = (s, text, o) => T(s, text, Object.assign({ x: 0.6, y: 0.35, w: 12.1, h: 1.25, fontFace: HEAD, fontSize: 32, bold: true, color: DEEP, valign: "middle" }, o));
const icon = (s, name, tone, x, y, d) => s.addImage({ path: path.join(ART, `i-${name}-${tone}.png`), x, y, w: d, h: d, altText: "" });
const disc = (s, x, y, d, fill, name, tone) => {
  s.addShape(pres.ShapeType.ellipse, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill, width: 0 } });
  icon(s, name, tone, x + d * 0.25, y + d * 0.25, d * 0.5);
};
const numDisc = (s, x, y, d, fill, label, color) => {
  s.addShape(pres.ShapeType.ellipse, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill, width: 0 } });
  T(s, label, { x, y, w: d, h: d, align: "center", valign: "middle", fontFace: HEAD, fontSize: Math.round(d * 40), bold: true, color });
};
const arrow = (s, x, y, w, color) => s.addShape(pres.ShapeType.rightArrow, { x, y, w, h: 0.3, fill: { color }, line: { color, width: 0 } });

// 1 -------------------------------------------------------------------------------------------
function slide1() {
  const s = pres.addSlide({ masterName: "FLOW" });
  T(s, "NullShift", { x: 0.8, y: 1.85, w: 7.0, h: 1.4, fontFace: HEAD, fontSize: 80, bold: true, color: WHITE });
  T(s, "A checkpoint between HR data and identity access", { x: 0.8, y: 3.35, w: 6.2, h: 1.3, fontSize: 28, color: PALE });
  T(s, "Board briefing   |   Information only   |   4 December 2026", { x: 0.8, y: 5.65, w: 7.2, h: 0.4, fontSize: 16, color: PALE });
  T(s, "A private engineering assessment. It is not a product.", { x: 0.8, y: 6.1, w: 7.2, h: 0.4, fontSize: 16, color: MIST });
  s.addNotes("Welcome. This briefing is for information only. No decision is requested today.\n\nNullShift is a checkpoint. It sits between a company's HR system and the system that turns HR data into access rights. The picture shows the idea. Many changes flow toward a gate. Most pass. An unusual change waits at the gate until a person decides.\n\nNullShift is a private engineering assessment. It is not a product, and no license has been chosen.");
}

// 2 -------------------------------------------------------------------------------------------
function slide2() {
  const s = pres.addSlide({ masterName: "LIGHT" });
  title(s, "One bad HR file can change who has access to what");
  T(s, [
    { text: "An HR system lists who works at the company, in which role and under which manager.", options: { breakLine: true, paraSpaceAfter: 16 } },
    { text: "An identity governance system (IGA) turns that list into accounts, groups and permissions.", options: { breakLine: true, paraSpaceAfter: 16 } },
    { text: "A mapping bug, a reorganization or an attack can alter thousands of records in one file. The IGA can apply them before a person looks.", options: {} },
  ], { x: 0.6, y: 1.85, w: 5.6, h: 4.4, fontSize: 20, color: TEXT });
  const xs = [6.8, 9.0, 11.2], names = ["HR system", "IGA", "Access rights"], subs = ["who works here", "builds accounts", "who can open what"], ic = ["FaUsers", "FaIdBadge", "FaDoorOpen"];
  xs.forEach((x, i) => {
    s.addShape(pres.ShapeType.ellipse, { x, y: 1.85, w: 1.5, h: 1.5, fill: { color: WHITE }, line: { color: MIST, width: 1.5 }, shadow: shadow() });
    icon(s, ic[i], "t", x + 0.43, 2.28, 0.64);
    T(s, names[i], { x: x - 0.2, y: 3.5, w: 1.9, h: 0.4, fontSize: 17, bold: true, align: "center", color: DEEP });
    T(s, subs[i], { x: x - 0.2, y: 3.92, w: 1.9, h: 0.4, fontSize: 13, align: "center", color: MUTED });
  });
  arrow(s, 8.4, 2.45, 0.5, JADE); arrow(s, 10.6, 2.45, 0.5, JADE);
  s.addShape(pres.ShapeType.line, { x: 8.65, y: 2.95, w: 0, h: 1.85, line: { color: EMBER, width: 2.5, dashType: "dash" } });
  card(s, 6.8, 4.8, 5.9, 1.15, EMBER, 0.575);
  T(s, "NullShift sits here. It holds an unusual batch until a person decides.", { x: 7.1, y: 4.85, w: 5.3, h: 1.05, fontSize: 17, bold: true, color: DEEP, align: "center", valign: "middle" });
  T(s, "This slide describes the problem in general terms. It quotes no statistic.", { x: 0.6, y: 6.45, w: 8, h: 0.35, fontSize: 12, color: MUTED });
  s.addNotes("Start with the problem in plain words.\n\nAn HR system is the list of who works here. An identity governance system, called an IGA, reads that list and creates accounts and permissions from it. If the list is wrong, the access rights become wrong, and the IGA applies the change on its own.\n\nA mapping bug, a reorganization or an attack can change thousands of records in one file. NullShift adds one question at that point: is this batch normal? If not, a person must decide.\n\nThis slide quotes no statistic. It describes the mechanism only.");
}

// 3 -------------------------------------------------------------------------------------------
function slide3() {
  const s = pres.addSlide({ masterName: "LIGHT" });
  title(s, "NullShift holds a suspicious batch until a person decides");
  const steps = [
    ["Seal", "FaLock", "The batch is frozen. The system records its exact fingerprint."],
    ["Check", "FaMagnifyingGlassChart", "The system tests that the data is complete and scores how unusual it is."],
    ["Hold", "FaHourglassHalf", "An unusual batch waits. Nothing goes to the IGA."],
    ["Decide", "FaUserCheck", "One person recommends. A different person approves. Only then the batch moves on."],
  ];
  steps.forEach((st, i) => {
    const x = 0.6 + i * 3.1, y = i % 2 ? 2.35 : 1.9;
    softCard(s, x, y, 2.85, 3.5, 0.4);
    disc(s, x + 0.3, y + 0.3, 0.95, TEAL, st[1], "w");
    numDisc(s, x + 2.2, y + 0.25, 0.46, EMBER, String(i + 1), DEEP);
    T(s, st[0], { x: x + 0.3, y: y + 1.45, w: 2.3, h: 0.5, fontFace: HEAD, fontSize: 24, bold: true, color: DEEP });
    T(s, st[2], { x: x + 0.3, y: y + 2.0, w: 2.3, h: 1.25, fontSize: 15, color: TEXT });
  });
  T(s, "A whole batch waits as one unit. The system does not release part of a suspect batch.", { x: 0.6, y: 6.2, w: 12.1, h: 0.6, fontSize: 20, bold: true, color: DEEP });
  s.addNotes("This is the whole idea in four steps.\n\nSeal: the batch is frozen and its exact fingerprint, a SHA-256 digest, is recorded. Any later change to the contents changes the fingerprint.\n\nCheck: the system tests that the data is complete and well formed, and it scores how unusual the batch is compared with history.\n\nHold: an unusual batch waits. Nothing reaches the IGA.\n\nDecide: one person recommends and a different person approves. The approval is bound to the exact fingerprint and version the person saw.");
}

// 4 -------------------------------------------------------------------------------------------
function slide4() {
  const s = pres.addSlide({ masterName: "LIGHT" });
  title(s, "How a batch travels through the system");
  const row1 = [["HR system", "source of the batch"], ["Ingest", "fetches the parts"], ["Seal", "freezes and fingerprints"], ["Assess", "tests and scores"], ["HELD", "waits for people"]];
  const row2 = [["Review screens", "recommend, then approve"], ["Decision", "bound to the fingerprint"], ["Outbox", "in the database"], ["Publisher", "sends under one lease"], ["IGA", "applies the change"]];
  const w = 2.05, gap = 0.47, h = 1.25;
  const pill = (r, i, y, fill, c1, c2) => {
    const x = 0.6 + i * (w + gap);
    card(s, x, y, w, h, fill, 0.625, fill === WHITE ? { shadow: shadow() } : {});
    T(s, r[0], { x: x + 0.1, y: y + 0.2, w: w - 0.2, h: 0.4, fontSize: 17, bold: true, align: "center", color: c1 });
    T(s, r[1], { x: x + 0.1, y: y + 0.65, w: w - 0.2, h: 0.45, fontSize: 12, align: "center", color: c2 });
    if (i < 4) arrow(s, x + w + 0.06, y + h / 2 - 0.15, 0.36, JADE);
  };
  row1.forEach((r, i) => i === 4 ? pill(r, i, 1.75, EMBER, DEEP, DEEP) : pill(r, i, 1.75, WHITE, DEEP, MUTED));
  row2.forEach((r, i) => i === 4 ? pill(r, i, 3.4, TEAL, WHITE, PALE) : pill(r, i, 3.4, WHITE, DEEP, MUTED));
  s.addShape(pres.ShapeType.line, { x: 11.65, y: 3.0, w: 0, h: 0.4, line: { color: EMBER, width: 2.5, dashType: "dash" } });
  card(s, 10.1, 5.0, 2.6, 0.7, PALE, 0.35);
  T(s, "Reconciler: reads the IGA back to confirm", { x: 10.2, y: 5.03, w: 2.4, h: 0.64, fontSize: 12, align: "center", valign: "middle", color: DEEP });
  T(s, "Each part runs as a separate program with its own database login.", { x: 0.6, y: 5.05, w: 8.8, h: 0.5, fontSize: 16, color: MUTED });
  card(s, 0.6, 6.05, 12.1, 0.75, DEEP, 0.375);
  T(s, "PostgreSQL with row-level security per tenant   |   write-once artifact files   |   sign-in with OpenID Connect (Keycloak)", { x: 0.8, y: 6.1, w: 11.7, h: 0.65, fontSize: 15, color: WHITE, align: "center", valign: "middle" });
  s.addNotes("This is the technical layer for the engineers on the board.\n\nTop row: the HR system sends a batch. Ingest fetches the parts. Seal freezes them and records the fingerprint. Assess runs the integrity tests and scores the batch. A batch that needs a person becomes HELD.\n\nBottom row: people use the review screens. A decision is recorded and bound to the fingerprint. The approval writes an outbox row in the same database transaction. A publisher sends the change to the IGA under a lease, so only one sender works per domain. A reconciler reads the IGA back and confirms what arrived.\n\nPostgreSQL holds the state, with row-level security per tenant. Artifact files are write-once. Sign-in uses OpenID Connect through Keycloak.");
}

// 5 -------------------------------------------------------------------------------------------
function slide5() {
  const s = pres.addSlide({ masterName: "LIGHT" });
  title(s, "Six rules the system never breaks");
  const rules = [
    ["Nothing moves without a decision", "FaFileSignature", "No change reaches the IGA unless a recorded decision allows it. The decision names the exact contents, the version and the model."],
    ["The detector only advises", "FaEye", "It can hold a batch. It can never release one."],
    ["Fail closed", "FaDoorClosed", "A missing answer, a crashed worker, a dead service or a late reply all mean: do not release."],
    ["No blind retry", "FaArrowsRotate", "After an unclear send, the system reads the IGA back. A person decides what happens next."],
    ["Two people", "FaUserGroup", "The person who recommends cannot approve the same batch."],
    ["Tenants are walled off", "FaLayerGroup", "The database itself stops one customer from reading the rows of another."],
  ];
  rules.forEach((r, i) => {
    const x = 0.6 + (i % 3) * 4.1, y = 1.75 + Math.floor(i / 3) * 2.5;
    softCard(s, x, y, 3.9, 2.3, 0.35);
    disc(s, x + 0.25, y + 0.25, 0.7, TEAL, r[1], "w");
    T(s, r[0], { x: x + 1.1, y: y + 0.25, w: 2.6, h: 0.7, fontSize: 18, bold: true, color: DEEP, valign: "middle" });
    T(s, r[2], { x: x + 0.3, y: y + 1.1, w: 3.35, h: 1.1, fontSize: 14, color: TEXT });
  });
  s.addNotes("These six rules are the safety contract of the project. They are the safety contract written in the project rules, and tests and a formal model check them.\n\nThe main one: nothing moves without a decision. The detector never has release authority. It can only hold a batch. When anything is unclear, such as a timeout or a crash, the answer is always: do not release.\n\nAfter an unclear send the system never sends again blindly. It reads the IGA back and a person decides.\n\nThe recommending person and the approving person must differ. The database enforces the wall between tenants.");
}

// 6 -------------------------------------------------------------------------------------------
function slide6() {
  const s = pres.addSlide({ masterName: "LIGHT" });
  title(s, "A reviewer sees plain words and the exact payload");
  const imgs = [["list.png", "Held batches wait for a decision. Terms link to a glossary."],
    ["detail-people.png", "A batch lists the people whose records change. The names are placeholders."],
    ["approve.png", "Approval shows the exact fingerprint and version. The server refuses the decision if anything changed."]];
  const w = 3.7, base = 5.2;
  imgs.forEach((im, i) => {
    const x = 0.6 + i * 4.2 + 0.1;
    const f = path.join(IMG, im[0]);
    const dim = require("child_process").execFileSync("python3", ["-I", "-c", "import sys;from PIL import Image;i=Image.open(sys.argv[1]);print(i.width,i.height)", f]).toString().trim().split(" ").map(Number);
    let h = w * dim[1] / dim[0], ww = w;
    if (h > 3.35) { h = 3.35; ww = h * dim[0] / dim[1]; }
    card(s, x - 0.12, base - h - 0.12, ww + 0.24, h + 0.24, WHITE, 0.2, { shadow: shadow() });
    s.addImage({ path: f, x, y: base - h, w: ww, h, altText: im[1] });
    T(s, im[1], { x: x - 0.05, y: 5.6, w: 3.8, h: 1.2, fontSize: 14, color: TEXT });
  });
  s.addNotes("These are the review screens. A reviewer needs no database knowledge. Every field has a plain name, and a glossary explains terms such as fingerprint, version and domain.\n\nLeft: the list of held batches. Middle: the detail of one batch with the people whose records change. All names in this demo are placeholders from synthetic data. Right: the approval step. It shows the exact fingerprint and version. If anything changed since the reviewer opened the batch, the server refuses the decision.\n\nThere are two screens, one in Python and one in Rust. Limits: no screen reader test, no accessibility audit and no study with real reviewers have been done.");
}

// 7 -------------------------------------------------------------------------------------------
function slide7() {
  const s = pres.addSlide({ masterName: "LIGHT" });
  title(s, "Tests, mutation checks and a formal model support the safety rules");
  const stats = [["592", "Python tests passed", "1 skipped"], ["49", "Rust tests passed", "against the real API"], ["96", "mutations caught", "81 of 81 Python, 15 of 15 Rust"], ["17", "defects fixed", "in the production sweep"]];
  const d = 2.15, gap = (12.1 - 4 * d) / 3;
  stats.forEach((st, i) => {
    const x = 0.6 + i * (d + gap);
    s.addShape(pres.ShapeType.ellipse, { x, y: 1.65, w: d, h: d, fill: { color: i % 2 ? DEEP : TEAL }, line: { color: i % 2 ? DEEP : TEAL, width: 0 }, shadow: shadow() });
    T(s, st[0], { x, y: 1.65, w: d, h: d, align: "center", valign: "middle", fontFace: HEAD, fontSize: 54, bold: true, color: WHITE });
    T(s, st[1], { x: x - 0.3, y: 3.95, w: d + 0.6, h: 0.4, align: "center", fontSize: 17, bold: true, color: DEEP });
    T(s, st[2], { x: x - 0.3, y: 4.35, w: d + 0.6, h: 0.55, align: "center", fontSize: 13, color: MUTED });
  });
  T(s, [
    { text: "A mutation check breaks one safety rule on purpose and expects the tests to fail. All 96 breaks were caught.", options: { bullet: true, breakLine: true, paraSpaceAfter: 8 } },
    { text: "The formal model (TLA+) explored 41,425 states and found no error. Four deliberately broken variants were each detected.", options: { bullet: true, breakLine: true, paraSpaceAfter: 8 } },
    { text: "Dependency scans found no known vulnerability in 52 Python packages and 112 Rust crates.", options: { bullet: true } },
  ], { x: 0.6, y: 5.0, w: 12.1, h: 1.55, fontSize: 15 });
  T(s, "Finite tests cannot prove that no defect remains.", { x: 0.6, y: 6.6, w: 9, h: 0.35, fontSize: 12, color: MUTED });
  s.addNotes("These numbers come from the production readiness report.\n\nThe Python suite was run again independently on 4 December 2026: 592 passed and 1 skipped. The other counts are from the report of the engineering session.\n\nA mutation check is a test of the tests. It breaks one safety rule at a time and expects at least one test to fail. 96 of 96 breaks were detected.\n\nA formal model checks every reachable state of a simplified version of the release logic. It explored 41,425 states with no error.\n\nHonest limit: a finite set of tests cannot prove that no defect remains. The tests ran on one computer with synthetic data.");
}

// 8 -------------------------------------------------------------------------------------------
function slide8() {
  const s = pres.addSlide({ masterName: "LIGHT" });
  title(s, "A batch of one million records finished in 33.6 minutes");
  const stats = [["1,000,000", "employee records in one batch"], ["3.6 GiB", "peak memory, all processes together"], ["1 : 1", "changes sent equal changes in the target ledger"]];
  stats.forEach((st, i) => {
    const y = 1.75 + i * 1.5;
    T(s, st[0], { x: 0.6, y, w: 3.8, h: 0.8, fontFace: HEAD, fontSize: 44, bold: true, color: TEAL });
    T(s, st[1], { x: 0.6, y: y + 0.82, w: 3.9, h: 0.5, fontSize: 15, color: TEXT });
  });
  softCard(s, 4.85, 1.65, 7.85, 3.8, 0.35);
  s.addChart(pres.charts.BAR, [{ name: "Seconds", labels: ["NullShift stages", "Publish to the mock IGA"], values: [20.4, 1928.3] }], {
    x: 5.05, y: 1.8, w: 7.45, h: 3.5, barDir: "bar", chartColors: [JADE], showTitle: true, title: "First load, wall seconds per stage group",
    titleFontFace: BODY, titleFontSize: 15, titleColor: DEEP, showValue: true, dataLabelPosition: "outEnd", dataLabelFontFace: BODY, dataLabelFontSize: 14, dataLabelColor: DEEP,
    catAxisLabelFontFace: BODY, catAxisLabelFontSize: 13, catAxisLabelColor: TEXT, valAxisLabelFontFace: BODY, valAxisLabelFontSize: 12, valAxisLabelColor: MUTED,
    valGridLine: { color: "D9E6E1", size: 0.75 }, catGridLine: { style: "none" }, showLegend: false, valAxisMaxVal: 2400, dataLabelFormatCode: "#,##0.0",
  });
  T(s, "One run, on one computer. The owner replaced the 60-minute limit and set an 8 GiB memory cap. NullShift stages are fetch, seal, assess, approve and reconcile. The long stage is the mock IGA writing its ledger. A real IGA was not measured.", { x: 4.85, y: 5.65, w: 7.85, h: 1.1, fontSize: 14, color: MUTED });
  s.addNotes("This is the scale test. One batch of one million employee records went through every stage: fetch, seal, assess, approve, publish and reconcile. It finished in 2,015 seconds, which is 33.6 minutes.\n\nThe chart shows where the time went. NullShift's own stages took 20.4 seconds for the first load. Publishing to the mock IGA took 1,928 seconds. The mock IGA writes one ledger row per change, and that explains the wait. This says nothing about a real IGA.\n\nPeak memory across all processes was 3.6 GiB. The ledger of the target held exactly the changes that were sent.\n\nHonest limits: this is one run. The original acceptance scope set a 60-minute limit and a 10 GiB memory limit. The owner replaced them for this run with an 8 GiB memory cap and no time limit, so the report labels it an extended-limit run. A real IGA, real HR data and other hardware were not tested.");
}

// 9 -------------------------------------------------------------------------------------------
function slide9() {
  const s = pres.addSlide({ masterName: "LIGHT" });
  title(s, "Detection finds 67 percent of fault days at a 1 percent hold budget");
  softCard(s, 0.6, 1.65, 6.5, 4.15, 0.35);
  s.addChart(pres.charts.BAR, [{ name: "Fault days found (percent)", labels: ["0.5 %", "1 %", "2 %", "5 %"], values: [65.1, 67.0, 72.6, 86.0] }], {
    x: 0.8, y: 1.8, w: 6.1, h: 3.85, barDir: "col", chartColors: [JADE], showTitle: true, title: "Fault days found, by hold budget on normal days",
    titleFontFace: BODY, titleFontSize: 15, titleColor: DEEP, showValue: true, dataLabelPosition: "outEnd", dataLabelFontFace: BODY, dataLabelFontSize: 14, dataLabelColor: DEEP, dataLabelFormatCode: "0.0",
    catAxisLabelFontFace: BODY, catAxisLabelFontSize: 13, catAxisLabelColor: TEXT, valAxisLabelFontFace: BODY, valAxisLabelFontSize: 12, valAxisLabelColor: MUTED,
    valGridLine: { color: "D9E6E1", size: 0.75 }, catGridLine: { style: "none" }, showLegend: false, valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 25,
  });
  card(s, 0.6, 6.0, 6.5, 0.65, CLAY, 0.325);
  T(s, "Goal: 95 percent. The goal was not met.", { x: 0.6, y: 6.0, w: 6.5, h: 0.65, fontSize: 18, bold: true, color: WHITE, align: "center", valign: "middle" });
  T(s, [
    { text: "At a 1 percent budget, 4 of 754 normal days were held by mistake (0.53 percent).", options: { bullet: true, breakLine: true, paraSpaceAfter: 10 } },
    { text: "Slow, gradual corruption was caught in 85 of 85 episodes. The early days of an episode are the ones missed.", options: { bullet: true, breakLine: true, paraSpaceAfter: 10 } },
    { text: "Broken or replayed data pages were stopped in 112 of 112 test cases. They cover five fault kinds.", options: { bullet: true, breakLine: true, paraSpaceAfter: 10 } },
    { text: "All data is synthetic. The same engineer generated and evaluated the data, with no blinding.", options: { bullet: true } },
  ], { x: 7.5, y: 1.75, w: 5.2, h: 4.7, fontSize: 16 });
  T(s, "A fault day is a simulated day with an injected fault. The hold budget is the share of normal days the system may hold.", { x: 0.6, y: 6.8, w: 11, h: 0.3, fontSize: 12, color: MUTED });
  s.addNotes("This slide gives the detection results exactly as measured, including the part that missed its goal.\n\nThe test used simulated company histories. A fault day is a day with an injected fault, such as a bulk wrong designation or a corrupted manager link. The hold budget is the share of normal days the system is allowed to hold. A higher budget finds more faults and costs reviewers more work.\n\nAt a 1 percent budget, the system found 696 of 1,039 fault days, which is 67.0 percent. At 5 percent it found 86.0 percent. The goal of 95 percent was not met at any budget tested. Reaching it would need the system to hold about a quarter of normal days, which is too many.\n\nOn normal days, 4 of 754 were held by mistake at the 1 percent budget. The statistical interval includes values above 1 percent, so the report says the 1 percent target is not shown with certainty.\n\nStrengths: gradual corruption was caught at episode level in 85 of 85 cases. Integrity faults, such as missing, duplicate or replayed data pages, were stopped in 112 of 112 test cases, but they cover only five fault kinds.\n\nLimits: all data is synthetic. The same engineer generated and evaluated the data. This is not a measurement on real HR data.");
}

// 10 ------------------------------------------------------------------------------------------
function slide10() {
  const s = pres.addSlide({ masterName: "LIGHT" });
  title(s, "Ready for a supervised trial on synthetic data. Real identity data needs five more items");
  card(s, 0.6, 1.75, 5.9, 4.8, PALE, 0.45);
  disc(s, 0.95, 2.1, 0.8, TEAL, "FaCheck", "w");
  T(s, "Supervised trial on one host with synthetic data", { x: 1.95, y: 2.05, w: 4.3, h: 0.9, fontSize: 19, bold: true, color: DEEP, valign: "middle" });
  T(s, [
    { text: "Safety rules held under every test, drill and mutation that ran.", options: { bullet: true, breakLine: true, paraSpaceAfter: 10 } },
    { text: "Real drills passed: service restart, database stop, a forced kill, backup and restore.", options: { bullet: true, breakLine: true, paraSpaceAfter: 10 } },
    { text: "Start, stop, backup and rollback are written as runbooks.", options: { bullet: true } },
  ], { x: 1.0, y: 3.3, w: 5.2, h: 3.0, fontSize: 16 });
  card(s, 6.8, 1.75, 5.9, 4.8, CLAYTINT, 0.45);
  disc(s, 7.15, 2.1, 0.8, CLAY, "FaTriangleExclamation", "w");
  T(s, "Real identity data, until these are done", { x: 8.15, y: 2.05, w: 4.3, h: 0.9, fontSize: 19, bold: true, color: DEEP, valign: "middle" });
  T(s, [
    { text: "TLS for the Rust screen.", options: { bullet: true, breakLine: true, paraSpaceAfter: 8 } },
    { text: "Keycloak in production mode. It never ran that way here.", options: { bullet: true, breakLine: true, paraSpaceAfter: 8 } },
    { text: "A store for secrets.", options: { bullet: true, breakLine: true, paraSpaceAfter: 8 } },
    { text: "A command to train a first model for a new tenant.", options: { bullet: true, breakLine: true, paraSpaceAfter: 8 } },
    { text: "A test against a real IGA.", options: { bullet: true } },
  ], { x: 7.2, y: 3.3, w: 5.2, h: 3.0, fontSize: 16 });
  s.addNotes("This is the production readiness verdict from the final report.\n\nGo for a supervised trial on one host with synthetic data. The safety rules held under every test, drill and mutation that ran. The drills were real: a service restart under systemd, a database stop and start, a forced kill, and a backup and restore.\n\nNo-go for real identity data until the list on the right is done. TLS for the Rust screen is missing. Keycloak never ran in production mode here. Secret storage, a command to train a first model for a new tenant, and a test against a real IGA are open.");
}

// 11 ------------------------------------------------------------------------------------------
function slide11() {
  const s = pres.addSlide({ masterName: "LIGHT" });
  title(s, "What the evidence does not show");
  const rows = [
    ["Real IGA", "Blocked. The candidate (midPoint) uses the EUPL-1.2 license. The owner has not confirmed a release or the license position. A legal decision and an isolated test system are needed."],
    ["Real data", "Every result comes from synthetic data. Real HR data may behave differently."],
    ["Independence", "One engineer built, generated and evaluated. No independent human review took place."],
    ["Reviewers", "No study with real reviewers, no accessibility audit and no screen reader test."],
    ["Scale and load", "One 1M run with a mock IGA. Three tenants at once were not run."],
    ["Open requirements", "Four requirements are not built: connector capability declarations, a rule for high-impact batches with a low score, a Parquet history layer and a rebuild-from-artifacts test."],
  ];
  rows.forEach((r, i) => {
    const x = 0.6 + (i % 2) * 6.15, y = 1.75 + Math.floor(i / 2) * 1.65;
    softCard(s, x, y, 5.95, 1.5, 0.3);
    s.addShape(pres.ShapeType.ellipse, { x: x + 0.25, y: y + 0.27, w: 0.2, h: 0.2, fill: { color: i === 0 ? CLAY : JADE }, line: { color: i === 0 ? CLAY : JADE, width: 0 } });
    T(s, r[0], { x: x + 0.6, y: y + 0.17, w: 5.1, h: 0.4, fontSize: 17, bold: true, color: DEEP, valign: "middle" });
    T(s, r[1], { x: x + 0.3, y: y + 0.65, w: 5.4, h: 0.8, fontSize: 13, color: TEXT });
  });
  s.addNotes("Be direct about the limits. This slide lists what the evidence does not show.\n\nReal IGA: the check against a real identity governance product is blocked. The candidate, midPoint, is licensed under the EUPL-1.2. The owner has not confirmed a release or the license position, and only a development tag was seen. A legal decision and an isolated test system are needed first.\n\nReal data: all results come from synthetic data.\n\nIndependence: one engineer built the system and also generated and evaluated the test data. Reviews by an external reviewer took place, but no independent human review.\n\nReviewers: no study with real reviewers, no accessibility audit and no screen reader test.\n\nScale: one 1M run against a mock IGA. Three tenants at once were not run.\n\nFour requirements are not built.");
}

// 12 ------------------------------------------------------------------------------------------
function slide12() {
  const s = pres.addSlide({ masterName: "CALM" });
  T(s, "Options for the next stage", { x: 0.8, y: 0.6, w: 11.5, h: 0.9, fontFace: HEAD, fontSize: 38, bold: true, color: WHITE, valign: "middle" });
  const opts = [
    ["A", "Supervised trial", "Run with synthetic data and real reviewers. It measures the review workload and tests the screens with people."],
    ["B", "Real IGA validation", "Needs a license decision, a supported release and an isolated test system. It removes the largest open question."],
    ["C", "Production hardening", "TLS, Keycloak in production mode, secret storage, persistent sessions and a first-model command."],
  ];
  opts.forEach((o, i) => {
    const x = 0.8 + i * 4.0;
    card(s, x, 1.95, 3.75, 3.6, WHITE, 0.4, { fill: { color: WHITE, transparency: 90 }, line: { color: MIST, width: 1 } });
    numDisc(s, x + 0.3, 2.25, 0.8, EMBER, o[0], DEEP);
    T(s, o[1], { x: x + 0.3, y: 3.3, w: 3.2, h: 0.6, fontFace: HEAD, fontSize: 22, bold: true, color: WHITE });
    T(s, o[2], { x: x + 0.3, y: 3.95, w: 3.2, h: 1.5, fontSize: 16, color: PALE });
  });
  T(s, "These are options. The board decides nothing today. Questions are welcome.", { x: 0.8, y: 5.95, w: 11.5, h: 0.6, fontSize: 20, color: WHITE });
  s.addNotes("These options are for discussion only. The board decides nothing today.\n\nA: a supervised trial on synthetic data with real reviewers. It measures the review workload and tests the screens with people, which no study has done yet.\n\nB: real IGA validation. It removes the largest open question, but needs a license decision, a supported release and an isolated test system.\n\nC: production hardening, the list on slide 10. A and C can run together. B depends on the legal decision. No cost or date estimate exists in the repository, so none is given here.\n\nInvite questions. The question sheet has the hard questions with answers.");
}

[slide1, slide2, slide3, slide4, slide5, slide6, slide7, slide8, slide9, slide10, slide11, slide12].forEach((f) => f());

(async () => {
  fs.mkdirSync(path.dirname(OUT), { recursive: true });
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})();
