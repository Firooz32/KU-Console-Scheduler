// Builds the thesis defence deck: docs/presentation/KU_Scheduler_Defence.pptx
// Run:  NODE_PATH=<folder with pptxgenjs, react-icons, react, react-dom, sharp> node build_deck.js <applyTheme.js path>
// Every number on the slides comes from docs/thesis/src (Chapters 1 to 5) or docs/RESUME.md.
const path = require("path");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");
const { applyTheme } = require(process.argv[2]);

const ROOT = path.resolve(__dirname, "..", "..");
const FIG = (f) => path.join(ROOT, "docs", "thesis", "figures", f);
const OUT = path.join(__dirname, "KU_Scheduler_Defence.pptx");

// Hex copies of the theme, for chart options that take hex only.
const HEX = {
  dk1: "1F2A2E", lt1: "FFFFFF", dk2: "0E4D45", lt2: "EAF4F1",
  accent1: "13806F", accent2: "E8892B", accent3: "2F5D8A", accent4: "C0392B",
  accent5: "6B7C80", accent6: "F4C542", hlink: "13806F", folHlink: "2F5D8A",
};
const THEME = { name: "KU Scheduler", headFontFace: "Century Gothic", bodyFontFace: "Century Gothic", colors: HEX };

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9"; // 10 x 5.625 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Constraint-Based Multi-Objective Scheduling of University Staff";
pres.author = "Taohiduzzaman Firoz and Antu Ghosh Shanto";
pres.company = "CSE Discipline, Khulna University";
const C = pres.SchemeColor;
const SHORT = "Constraint-Based Multi-Objective Scheduling of University Staff";

// ---------- layouts ----------
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.22, w: 9.0, h: 0.66,
        fontFace: "Century Gothic", fontSize: 32, bold: true, color: C.text2, valign: "middle", margin: 0 }, text: "" } },
    { text: { text: SHORT, options: { x: 0.5, y: 5.28, w: 6.5, h: 0.25, fontSize: 9, color: C.accent5, margin: 0 } } },
  ],
});
pres.defineSlideMaster({
  title: "SECTION",
  background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 2.35, w: 8.0, h: 0.95,
        fontFace: "Century Gothic", fontSize: 40, bold: true, color: C.background1, valign: "middle", align: "left", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({ title: "PLAIN", background: { color: C.background1 }, objects: [] });

// ---------- icons ----------
const ICONS = {};
async function icon(name, color) {
  const key = name + color;
  if (!ICONS[key]) {
    const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(fa[name], { color: "#" + color, size: 256 }));
    const png = await sharp(Buffer.from(svg)).resize(256, 256).png().toBuffer();
    ICONS[key] = "image/png;base64," + png.toString("base64");
  }
  return ICONS[key];
}

// ---------- helpers ----------
const slides = [];
const dark = new Set(); // slides on the dark SECTION layout
function content(title, section) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title" });
  slides.push(s);
  return s;
}
function card(s, x, y, w, h, fill) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08,
    fill: { color: fill || C.background2 }, line: { color: fill || C.background2, width: 0 } });
}
async function badge(s, name, x, y, d, fill) {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill || C.accent1 }, line: { color: fill || C.accent1, width: 0 } });
  const p = d * 0.22;
  s.addImage({ data: await icon(name, "FFFFFF"), x: x + p, y: y + p, w: d - 2 * p, h: d - 2 * p });
}
function txt(s, text, o) {
  s.addText(text, Object.assign({ isTextBox: true, fontSize: 14, color: C.text1, valign: "top", margin: 0 }, o));
}
function cite(s, text) {
  txt(s, text, { x: 0.5, y: 5.0, w: 8.9, h: 0.25, fontSize: 9, italic: true, color: C.accent5 });
}
function caption(s, text, x, y, w) {
  txt(s, text, { x, y, w, h: 0.3, fontSize: 11, bold: true, color: C.text2, align: "center" });
}
const H = (t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: HEX.dk2 }, valign: "middle" } });
function table(s, rows, o) {
  const body = rows.map((r, i) => i === 0 ? r.map((c) => (typeof c === "string" ? H(c) : c)) : r.map((c) =>
    typeof c === "string" ? { text: c, options: { fill: { color: i % 2 ? "FFFFFF" : HEX.lt2 } } } : c));
  s.addTable(body, Object.assign({ fontFace: "Century Gothic", fontSize: 12, color: HEX.dk1, valign: "middle",
    border: { type: "solid", pt: 0.75, color: "C9DDD7" }, margin: [3, 5, 3, 5] }, o));
}
function bullets(s, items, o) {
  s.addText(items.map((t, i) => ({ text: t, options: { bullet: { indent: 14 }, breakLine: i < items.length - 1, paraSpaceAfter: 6 } })),
    Object.assign({ isTextBox: true, fontSize: 15, color: C.text1, valign: "top", margin: 0 }, o));
}
function section(num, title, sub, name) {
  pres.addSection({ title: name });
  const s = pres.addSlide({ masterName: "SECTION", sectionTitle: name });
  s.addText(title, { placeholder: "title" });
  txt(s, num, { x: 0.8, y: 1.45, w: 2, h: 0.9, fontSize: 54, bold: true, fontFace: "Century Gothic", color: C.accent2 });
  txt(s, sub, { x: 0.8, y: 3.35, w: 7.6, h: 0.8, fontSize: 16, color: "D6EAE4" });
  dark.add(slides.length); slides.push(s);
}
const chartText = { catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", dataLabelFontFace: "+mn-lt",
  titleFontFace: "+mn-lt", catAxisLabelColor: HEX.dk1, valAxisLabelColor: HEX.accent5, catAxisLabelFontSize: 11,
  valAxisLabelFontSize: 10, dataLabelFontSize: 10, dataLabelColor: HEX.dk1, titleColor: HEX.dk2, titleFontSize: 13,
  valGridLine: { color: "DDE7E4", size: 0.5 }, catGridLine: { style: "none" } };

(async () => {
  // ================= 1. Title =================
  pres.addSection({ title: "Opening" });
  {
    const s = pres.addSlide({ masterName: "PLAIN", sectionTitle: "Opening" });
    slides.push(s);
    card(s, 6.75, 0, 3.25, 5.625, C.text2);
    card(s, 7.35, 0.55, 2.05, 2.42, "FFFFFF");
    s.addImage({ path: FIG("ku_logo.png"), x: 7.6, y: 0.75, w: 1.55, h: 2.02 });
    txt(s, "CSE Discipline\nKhulna University", { x: 6.95, y: 3.05, w: 2.85, h: 0.7, fontSize: 15, bold: true, color: C.background1, align: "center" });
    txt(s, "Thesis Defence\nDecember 2026", { x: 6.95, y: 4.15, w: 2.85, h: 0.6, fontSize: 13, color: "D6EAE4", align: "center" });
    txt(s, "Constraint-Based Multi-Objective Scheduling of University Staff",
      { x: 0.5, y: 0.55, w: 6.0, h: 1.4, fontSize: 30, bold: true, fontFace: "Century Gothic", color: C.text2, valign: "middle" });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.5, y: 2.2, w: 1.7, h: 0.38, rectRadius: 0.08, fill: { color: C.accent1 }, line: { color: C.accent1, width: 0 } });
    txt(s, "Presented By", { x: 0.5, y: 2.2, w: 1.7, h: 0.38, fontSize: 14, bold: true, color: C.background1, align: "center", valign: "middle" });
    card(s, 0.5, 2.8, 2.9, 0.95); card(s, 3.6, 2.8, 2.9, 0.95);
    txt(s, [{ text: "Taohiduzzaman Firoz", options: { bold: true, breakLine: true } }, { text: "Student ID: 210232" }],
      { x: 0.7, y: 2.92, w: 2.6, h: 0.7, fontSize: 15 });
    txt(s, [{ text: "Antu Ghosh Shanto", options: { bold: true, breakLine: true } }, { text: "Student ID: 210206" }],
      { x: 3.8, y: 2.92, w: 2.6, h: 0.7, fontSize: 15 });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.5, y: 4.05, w: 1.7, h: 0.38, rectRadius: 0.08, fill: { color: C.accent2 }, line: { color: C.accent2, width: 0 } });
    txt(s, "Supervised By", { x: 0.5, y: 4.05, w: 1.7, h: 0.38, fontSize: 14, bold: true, color: C.background1, align: "center", valign: "middle" });
    txt(s, [{ text: "Md. Farhan Sadique", options: { bold: true, breakLine: true } }, { text: "Lecturer, CSE Discipline, Khulna University" }],
      { x: 2.4, y: 4.0, w: 4.2, h: 0.6, fontSize: 14 });
  }

  // ================= 2. Outline =================
  {
    const s = content("Outline", "Opening");
    const items = [["FaLightbulb", "Introduction", "Background and objectives"],
      ["FaBook", "Literature Review", "Works and research gaps"],
      ["FaCogs", "Methodology", "Data, model, algorithm"],
      ["FaChartBar", "Results and Analysis", "Answers to four questions"],
      ["FaFlagCheckered", "Conclusion", "Limits and future work"],
      ["FaListUl", "References", "IEEE numbered list"]];
    for (let i = 0; i < 6; i++) {
      const x = 0.5 + (i % 3) * 3.05, y = 1.2 + Math.floor(i / 3) * 1.85;
      card(s, x, y, 2.85, 1.6);
      txt(s, String(i + 1).padStart(2, "0"), { x: x + 0.2, y: y + 0.25, w: 1.0, h: 0.5, fontSize: 26, bold: true, color: C.accent2 });
      txt(s, items[i][1], { x: x + 0.2, y: y + 0.92, w: 2.5, h: 0.3, fontSize: 16, bold: true, color: C.text2 });
      txt(s, items[i][2], { x: x + 0.2, y: y + 1.2, w: 2.5, h: 0.3, fontSize: 12, color: C.accent5 });
    }
  }

  // ================= Introduction =================
  section("01", "Introduction", "Background, the problem, motivation, objectives and research questions", "Introduction");
  {
    const s = content("Background", "Introduction");
    txt(s, "A university needs its support staff on the right task, at the right place, on the right shift. Today such rosters are usually made by hand.",
      { x: 0.5, y: 1.1, w: 9.0, h: 0.6, fontSize: 16 });
    const cards = [["FaTasks", "Tasks", "24 standing tasks. Each names a role, a kind of work, a place, a time window and how often it is done."],
      ["FaUsers", "Staff", "125 workers in 9 roles: cleaners, drivers, guards, electricians, plumbers and more."],
      ["FaGavel", "Rules", "Rest between shifts, a weekly hour cap, leave, skills, and place and gender limits."]];
    for (let i = 0; i < 3; i++) {
      const x = 0.5 + i * 3.05;
      card(s, x, 1.95, 2.85, 2.35);
      txt(s, cards[i][1], { x: x + 0.2, y: 2.15, w: 2.4, h: 0.35, fontSize: 18, bold: true, color: C.text2 });
      txt(s, cards[i][2], { x: x + 0.2, y: 2.6, w: 2.45, h: 1.6, fontSize: 14 });
    }
    txt(s, "Example task: the washrooms of Aparajita Hall need 8 hours of cleaning every morning.",
      { x: 0.5, y: 4.5, w: 9.0, h: 0.35, fontSize: 14, italic: true, color: C.accent1 });
  }
  {
    const s = content("Statement of the Problem", "Introduction");
    txt(s, "Staff a list of university tasks over a period of days. Meet every demand exactly and break no hard rule. Among the legal schedules, three goals pull apart:",
      { x: 0.5, y: 1.1, w: 9.0, h: 0.65, fontSize: 16 });
    const g = [["FaMoneyBillWave", "Cost", "Wage cost, with night, weekend and overtime pay.", C.accent3],
      ["FaBalanceScale", "Fairness", "Even workload over the last eight weeks plus the new shifts.", C.accent1],
      ["FaHeart", "Preference", "Fit with each worker's preferred shifts and skill level.", C.accent2]];
    for (let i = 0; i < 3; i++) {
      const x = 0.5 + i * 3.05;
      card(s, x, 2.0, 2.85, 2.15);
      await badge(s, g[i][0], x + 1.1, 2.15, 0.65, g[i][3]);
      txt(s, g[i][1], { x: x + 0.2, y: 2.9, w: 2.45, h: 0.35, fontSize: 18, bold: true, color: C.text2, align: "center" });
      txt(s, g[i][2], { x: x + 0.2, y: 3.28, w: 2.45, h: 0.6, fontSize: 13, align: "center" });
    }
    txt(s, "No single schedule is best on all three. So we return a set of trade-offs and show four of them: the cheapest, the fairest, the best fit and a balanced one.",
      { x: 0.5, y: 4.3, w: 9.0, h: 0.65, fontSize: 14, bold: true, color: C.text2 });
  }
  {
    const s = content("Motivation", "Introduction");
    const st = [["41 %", "of 52 multi-objective rostering papers study nurse rostering. None schedules university support staff [1]."],
      ["≈ 30 %", "of the scheduling systems described in research are put into practice [4]."],
      ["< 20 %", "of multi-objective rostering papers reach practice [1]."]];
    for (let i = 0; i < 3; i++) {
      const x = 0.5 + i * 3.05;
      card(s, x, 1.15, 2.85, 2.2);
      txt(s, st[i][0], { x: x + 0.2, y: 1.3, w: 2.45, h: 0.8, fontSize: 40, bold: true, fontFace: "Century Gothic", color: C.accent2 });
      txt(s, st[i][1], { x: x + 0.2, y: 2.15, w: 2.45, h: 1.1, fontSize: 13 });
    }
    bullets(s, ["Fairness over several planning periods is named as the most important open direction [2].",
      "Penalty-based searches can return schedules that break labour rules [6], [12]."], { x: 0.5, y: 3.6, w: 9.0, h: 1.2, fontSize: 15 });
    cite(s, "[1] Böðvarsdóttir and Stidsen, 2025;  [2] Fuchs et al., 2025;  [4] Xue et al., 2025;  [6] Patel et al., 2025;  [12] Abayomi-Alli et al., 2022");
  }
  {
    const s = content("Objectives", "Introduction");
    const ob = ["State the scheduling of university support staff as a constrained problem with three objectives: cost, fairness of the cumulative workload, and preference and skill fit.",
      "Develop a constraint-aware memetic NSGA-II that returns only schedules that break no hard rule, and that explains a task it cannot staff.",
      "Implement the method as one Python program that reads all input from spreadsheets, schedules every task at once for any number of days, and updates the sheets after a schedule is assigned.",
      "Show that the program gives the same schedules as the earlier implementation, and measure its run time."];
    for (let i = 0; i < 4; i++) {
      const y = 1.1 + i * 0.97;
      card(s, 0.5, y, 9.0, 0.82);
      s.addShape(pres.shapes.OVAL, { x: 0.68, y: y + 0.16, w: 0.5, h: 0.5, fill: { color: C.accent1 }, line: { color: C.accent1, width: 0 } });
      txt(s, String(i + 1), { x: 0.68, y: y + 0.16, w: 0.5, h: 0.5, fontSize: 18, bold: true, color: C.background1, align: "center", valign: "middle" });
      txt(s, ob[i], { x: 1.4, y: y + 0.08, w: 7.95, h: 0.66, fontSize: 14, valign: "middle" });
    }
  }
  {
    const s = content("Research Questions", "Introduction");
    const rq = [["RQ1", "All tasks at once", "Can one program that reads only spreadsheets schedule every task for any number of days, with no broken hard rule?"],
      ["RQ2", "The same method", "Does it give exactly the same schedules as the earlier implementation, also after an assigned schedule updates the sheets?"],
      ["RQ3", "Run time", "How long does a run take, and how does the time grow with the number of days?"],
      ["RQ4", "Impossible tasks", "When a task cannot be staffed, does it name the blocking rule and the smallest change, and still schedule the rest?"]];
    for (let i = 0; i < 4; i++) {
      const x = 0.5 + (i % 2) * 4.6, y = 1.1 + Math.floor(i / 2) * 1.95;
      card(s, x, y, 4.4, 1.75);
      txt(s, rq[i][0], { x: x + 0.2, y: y + 0.15, w: 0.9, h: 0.45, fontSize: 22, bold: true, fontFace: "Century Gothic", color: C.accent2 });
      txt(s, rq[i][1], { x: x + 1.1, y: y + 0.2, w: 3.1, h: 0.4, fontSize: 16, bold: true, color: C.text2 });
      txt(s, rq[i][2], { x: x + 0.2, y: y + 0.7, w: 4.0, h: 0.95, fontSize: 14 });
    }
  }

  // ================= Literature =================
  section("02", "Literature Review", "What earlier works did, what they left open, and where this thesis fits", "Literature Review");
  {
    const s = content("Literature Review Summary", "Literature Review");
    table(s, [["Ref.", "Year", "Domain", "Method", "Main limitation"],
      ["[1]", "2025", "Review, 52 papers", "Literature review", "Most work still uses weighted sums"],
      ["[2]", "2025", "Review, 97 hospital papers", "Literature review", "Hospitals only"],
      ["[4]", "2025", "Retail, flexible shifts", "MILP + memetic algorithm", "Hours, days and rest are soft penalties"],
      ["[5]", "2025", "Restaurant, 11 skills", "Two-stage integer programme", "Stage 2 is a weighted sum"],
      ["[6]", "2025", "Hospital units", "NSGA-II, 3 objectives", "Rest and availability soft; may break them"],
      ["[7]", "2023", "Nurses, 61 staff", "NSGA-II, epsilon-constraint", "Fairness within one period"],
      ["[12]", "2022", "Nurses, 151 staff", "GA with tabu memory", "0.5 % clashes in final schedules"],
      ["[16]", "2025", "Physicians, 3 departments", "MIP, web interface", "One department; rest look-back only"],
      [{ text: "Ours", options: { bold: true, fill: { color: "FCE9D6" } } }, { text: "2026", options: { fill: { color: "FCE9D6" } } },
        { text: "University staff, 9 roles", options: { fill: { color: "FCE9D6" } } }, { text: "Constraint-aware memetic NSGA-II", options: { fill: { color: "FCE9D6" } } },
        { text: "Not yet used by office staff", options: { fill: { color: "FCE9D6" } } }]],
      { x: 0.5, y: 1.05, w: 9.0, colW: [0.6, 0.6, 2.2, 2.6, 3.0], fontSize: 11, rowH: 0.36 });
    cite(s, "Full table with sixteen works: Table 2.1 of the thesis. References on the last slides.");
  }
  {
    const s = content("Closest Works: Detailed Comparison", "Literature Review");
    const O = (t) => ({ text: t, options: { bold: true, fill: { color: "FCE9D6" } } });
    const A = (t) => ({ text: t, options: { bold: true, color: HEX.dk2 } });
    table(s, [["", "Xue et al. [4]", "İşeri et al. [5]", "Patel et al. [6]", O("This thesis")],
      [A("Domain"), "Retail, flexible shifts", "Restaurant, 121 staff, 11 skills", "Hospital units", O("University staff, 9 roles")],
      [A("Method"), "Integer programme + memetic algorithm", "Two-stage integer programme", "NSGA-II", O("Memetic NSGA-II")],
      [A("Objectives"), "One weighted penalty", "Over- vs understaffing front, then weighted sum", "Cost, service failure, dissatisfaction", O("Cost, fairness, preference fit")],
      [A("Hard rules"), "Hours, days, rest are penalties", "Kept by the integer programme", "Rest, availability are penalties", O("All kept; separate check")],
      [A("Fairness"), "Within one period", "4-week look-back of preference ranks", "Not defined", O("8 weeks of hours, own objective")],
      [A("What the user gets"), "One weighted solution", "One schedule from stage 2", "One balanced point", O("Four representatives")],
      [A("Impossible task"), "Absorbed by penalties", "Understaffing allowed", "Absorbed by penalties", O("Rule and smallest change named")]],
      { x: 0.5, y: 1.0, w: 9.0, colW: [1.45, 1.85, 1.9, 1.85, 1.95], fontSize: 11, rowH: 0.47 });
    cite(s, "From Chapter 2 and Table 4.11 of the thesis. Only what the papers report.");
  }
  {
    const s = content("What We Built On", "Literature Review");
    const w = [["Patel et al. [6]", "NSGA-II over three objectives, and a balanced pick from the front.",
        "Hard rules are kept, not penalised. Four picks instead of one.", "A penalty NSGA-II like theirs broke a rule in 12.7 to 89.5 % of its front; ours in 0 %."],
      ["Xue et al. [4]", "Memetic idea: genetic search plus repair. Only available, skilled workers in the encoding.",
        "Hours, rest and days are hard rules too. Three objectives, no weights.", "Their plain genetic algorithm struggled to find legal schedules."],
      ["İşeri et al. [5]", "Preference ranks, skill levels, and a look back at past weeks.",
        "We look back 8 weeks at hours, as an objective of its own (f2).", "Over 26 weeks, 30.4 to 86.7 % lower spread of hours than a look-back like theirs and two other rules."]];
    for (let i = 0; i < 3; i++) {
      const x = 0.5 + i * 3.05;
      card(s, x, 1.0, 2.85, 3.45);
      txt(s, w[i][0], { x: x + 0.15, y: 1.08, w: 2.55, h: 0.34, fontSize: 15, bold: true, color: C.text2 });
      const rows = [["Built on", C.accent1], ["Changed", C.accent2], ["Result", C.accent3]];
      rows.forEach((r, j) => {
        const y = 1.48 + j * 0.98;
        txt(s, r[0], { x: x + 0.15, y, w: 2.55, h: 0.22, fontSize: 11, bold: true, color: r[1] });
        txt(s, w[i][j + 1], { x: x + 0.15, y: y + 0.23, w: 2.6, h: 0.74, fontSize: 11 });
      });
    }
    card(s, 0.5, 4.55, 9.0, 0.48, "FCE9D6");
    txt(s, "Our method = the NSGA-II front [6], [17] + memetic repair and an allowed-worker encoding [4] + history-based fairness [5], ranked by constrained domination [18].",
      { x: 0.65, y: 4.55, w: 8.7, h: 0.48, fontSize: 11, bold: true, color: C.text2, valign: "middle" });
  }
  {
    const s = content("Research Gaps", "Literature Review");
    const gp = [["University support staff not studied", "Schedule a whole task list, one sub-problem per role"],
      ["Fairness over many weeks rarely optimised", "Fairness objective reads eight weeks of hours"],
      ["Little attention to the step after the front", "Pick four representatives and show them side by side"],
      ["Schedules may break hard rules", "Only allowed workers, repair, separate checker"],
      ["Weak proof that a method is better", "Compare with the earlier implementation and an exact solver"],
      ["Few methods reach practice", "One program that reads Excel-ready spreadsheets"]];
    for (let i = 0; i < 6; i++) {
      const x = 0.5 + (i % 3) * 3.05, y = 1.05 + Math.floor(i / 3) * 1.95;
      card(s, x, y, 2.85, 1.78);
      txt(s, "Gap " + (i + 1), { x: x + 0.2, y: y + 0.12, w: 1.5, h: 0.3, fontSize: 12, bold: true, color: C.accent2 });
      txt(s, gp[i][0], { x: x + 0.2, y: y + 0.42, w: 2.5, h: 0.55, fontSize: 14, bold: true, color: C.text2 });
      txt(s, gp[i][1], { x: x + 0.2, y: y + 1.02, w: 2.5, h: 0.65, fontSize: 13, color: C.accent1 });
    }
  }

  // ================= Methodology =================
  section("03", "Methodology", "Data, the problem model, the memetic NSGA-II and the assign step", "Methodology");
  {
    const s = content("Proposed System Overview", "Methodology");
    s.addImage({ path: FIG("fig_workflow.png"), x: 0.5, y: 1.0, w: 5.45, h: 3.73 });
    caption(s, "Figure 1: From the spreadsheets to the four schedules", 0.5, 4.75, 5.45);
    const st = ["Read the spreadsheets once", "Split the tasks by role", "Test if each demand can be met", "Run the memetic NSGA-II per role", "Check and print four schedules", "Assign one and update the sheets"];
    for (let i = 0; i < 6; i++) {
      const y = 1.05 + i * 0.64;
      s.addShape(pres.shapes.OVAL, { x: 6.25, y, w: 0.44, h: 0.44, fill: { color: i === 5 ? C.accent2 : C.accent1 }, line: { color: C.accent1, width: 0 } });
      txt(s, String(i + 1), { x: 6.25, y, w: 0.44, h: 0.44, fontSize: 14, bold: true, color: C.background1, align: "center", valign: "middle" });
      txt(s, st[i], { x: 6.85, y: y + 0.02, w: 2.7, h: 0.42, fontSize: 14, valign: "middle" });
    }
  }
  {
    const s = content("Dataset", "Methodology");
    const st = [["125", "workers"], ["9", "roles"], ["24", "tasks"], ["5", "shifts"], ["25", "places"]];
    for (let i = 0; i < 5; i++) {
      const x = 0.5 + i * 1.82;
      card(s, x, 1.05, 1.66, 1.15);
      txt(s, st[i][0], { x, y: 1.1, w: 1.66, h: 0.65, fontSize: 32, bold: true, fontFace: "Century Gothic", color: C.accent1, align: "center" });
      txt(s, st[i][1], { x, y: 1.75, w: 1.66, h: 0.3, fontSize: 13, color: C.text2, align: "center" });
    }
    table(s, [["Shift", "Name", "Time", "Hours", "Pay ×"],
      ["S1", "Morning", "06:00–14:00", "8", "1.0"], ["S2", "General day", "08:00–16:00", "8", "1.0"],
      ["S3", "Evening", "14:00–22:00", "8", "1.0"], ["S4", "Night", "22:00–06:00", "8", "1.25"], ["S5", "Short half-day", "09:00–13:00", "4", "1.0"]],
      { x: 0.5, y: 2.45, w: 5.0, colW: [0.65, 1.45, 1.4, 0.7, 0.8], fontSize: 12, rowH: 0.36 });
    card(s, 5.8, 2.45, 3.7, 2.2);
    txt(s, "About the data", { x: 6.0, y: 2.65, w: 3.3, h: 0.35, fontSize: 16, bold: true, color: C.text2 });
    txt(s, "Prepared from real information of Khulna University: its posts, buildings and halls. Staff details we did not have were assumed.",
      { x: 6.0, y: 3.25, w: 3.3, h: 1.3, fontSize: 13 });
    cite(s, "Week runs Sunday to Saturday; Friday and Saturday are the weekend. Rest 10 h, weekly cap 40 + 8 h overtime.");
  }
  {
    const s = content("Input: Spreadsheets", "Methodology");
    card(s, 0.5, 1.05, 4.2, 2.6, "1F2A2E");
    txt(s, "Settings.csv", { x: 0.7, y: 1.15, w: 3.8, h: 0.35, fontSize: 14, bold: true, color: C.accent6 });
    txt(s, "setting,value\nstart_date,2026-12-20\nnum_days,7\nseed,42\nassign_schedule,Balanced",
      { x: 0.7, y: 1.55, w: 3.8, h: 1.9, fontSize: 14, fontFace: "Courier New", color: "E8F1EE" });
    bullets(s, ["Empty start_date means today, or the day after the last assigned shift.",
      "num_days can be any whole number of at least 1.",
      "The same seed gives the same schedules."], { x: 0.5, y: 3.85, w: 4.2, h: 1.1, fontSize: 13 });
    table(s, [["File", "Rows", "Holds"],
      ["University_Tasks.csv", "24", "The tasks"], ["Staff.csv", "125", "Workers, 8-week hours"],
      ["Availability.csv", "875", "Free days and hours"], ["Leave_Unavailability.csv", "27", "Leave"],
      ["Skills.csv", "247", "Sub-skills and levels"], ["Preferences.csv", "125", "Preferred shifts"],
      ["Staff_Zones.csv", "981", "Allowed places"]],
      { x: 5.0, y: 1.05, w: 4.5, colW: [2.2, 0.55, 1.75], fontSize: 12, rowH: 0.42 });
  }
  {
    const s = content("Hard Constraints", "Methodology");
    table(s, [["", "Rule", "Program ID"],
      ["H1", "Exact demand coverage", "HC-1"], ["H2", "At most one shift per worker per day", "HC-7"],
      ["H3", "Minimum rest of 10 h between shifts", "HC-2"], ["H4", "Weekly hard cap, counting hours already assigned", "HC-3"],
      ["H5", "Availability, time window, weekend and night flags", "AVAIL …"], ["H6", "Approved leave", "LEAVE"],
      ["H7", "Sub-skill level and certificate", "HC-6"], ["H8", "Worker state; place and gender", "STATE, PLACE"]],
      { x: 0.5, y: 1.05, w: 5.9, colW: [0.5, 4.0, 1.4], fontSize: 12, rowH: 0.4 });
    card(s, 6.7, 1.05, 2.8, 3.6);
    txt(s, "V = 0", { x: 6.8, y: 1.45, w: 2.6, h: 0.6, fontSize: 32, bold: true, fontFace: "Century Gothic", color: C.accent1, align: "center" });
    txt(s, "Every printed schedule breaks no hard rule. A separate checker, which shares no code with the search, confirms it.",
      { x: 6.9, y: 2.25, w: 2.4, h: 2.2, fontSize: 14, align: "center" });
  }
  {
    const s = content("Three Objectives", "Methodology");
    const ob = [["FaMoneyBillWave", "f1  Cost", C.accent3, ["Pay for the new shifts", "Night shift × 1.25", "Weekend × 1.1", "Overtime extra × 2.0", "Overtime already paid is not counted again"]],
      ["FaBalanceScale", "f2  Fairness", C.accent1, ["Spread of 8-week hours plus new hours", "Plus 0.25 × spread of unpopular shifts", "History decides who should work more"]],
      ["FaHeart", "f3  Mismatch", C.accent2, ["Rank penalty: 1st 0, 2nd 1, other 2, avoided 3", "Times the worker's weight (1, 2 or 3)", "Plus the gap to the required skill level"]]];
    for (let i = 0; i < 3; i++) {
      const x = 0.5 + i * 3.05;
      card(s, x, 1.05, 2.85, 3.75);
      await badge(s, ob[i][0], x + 0.2, 1.22, 0.6, ob[i][2]);
      txt(s, ob[i][1], { x: x + 0.95, y: 1.33, w: 1.85, h: 0.4, fontSize: 18, bold: true, color: C.text2 });
      bullets(s, ob[i][3], { x: x + 0.2, y: 2.05, w: 2.5, h: 2.6, fontSize: 13 });
    }
    cite(s, "Each objective is scaled to [0, 1] with fixed bounds before any dominance test. Tables show raw values.");
  }
  {
    const s = content("Proposed Method", "Methodology");
    s.addImage({ path: FIG("fig_algorithm.png"), x: 1.05, y: 0.98, w: 7.9, h: 3.75 });
    caption(s, "Figure 2: One run of the constraint-aware memetic NSGA-II for one role", 0.5, 4.75, 9.0);
    cite(s, "NSGA-II [17] with Deb's constrained domination [18]");
  }
  {
    const s = content("How One Role Is Solved", "Methodology");
    const st = [["FaSeedling", "Start", "50 schedules: remembered ones first, then 30 % fairness-greedy, rest random"],
      ["FaRandom", "Crossover", "Probability 0.9, whole days from one parent"],
      ["FaExchangeAlt", "Mutation", "Each day 0.15: replace, swap or move"],
      ["FaWrench", "Repair", "Fixes broken cap, one-shift-a-day and rest rules"],
      ["FaSearchPlus", "Local search", "20 % of children, 8 tries, keep only a better one"],
      ["FaLayerGroup", "Survival", "Keep the best 50 by fronts and crowding; 200 generations"]];
    for (let i = 0; i < 6; i++) {
      const x = 0.5 + i * 1.52;
      card(s, x, 1.1, 1.38, 2.75);
      await badge(s, st[i][0], x + 0.41, 1.25, 0.56, i === 3 ? C.accent2 : C.accent1);
      txt(s, st[i][1], { x: x + 0.08, y: 1.9, w: 1.22, h: 0.35, fontSize: 14, bold: true, color: C.text2, align: "center" });
      txt(s, st[i][2], { x: x + 0.1, y: 2.3, w: 1.18, h: 1.5, fontSize: 12, align: "center" });
      if (i < 5) txt(s, "›", { x: x + 1.36, y: 2.2, w: 0.18, h: 0.4, fontSize: 22, bold: true, color: C.accent2, align: "center" });
    }
    card(s, 0.5, 4.05, 9.0, 0.82, "FCE9D6");
    txt(s, "From the final front, four representatives are taken: lowest f1, lowest f2, lowest f3 and a balanced knee point. A separate checker tests each one. Each role is solved on its own, and a schedule uses only allowed workers.",
      { x: 0.7, y: 4.12, w: 8.6, h: 0.7, fontSize: 13, valign: "middle" });
  }
  {
    const s = content("Assign Step and Next Run", "Methodology");
    const st = [["FaPlay", "Run", "Plan num_days from start_date"], ["FaCheckCircle", "Assign", "The schedule named in Settings.csv"],
      ["FaFileExcel", "Update sheets", "Assigned shifts, 8-week hours, schedule memory"], ["FaRedo", "Next run", "Plans the next days from the new state"]];
    for (let i = 0; i < 4; i++) {
      const x = 0.5 + i * 2.29;
      card(s, x, 1.15, 2.05, 2.05);
      await badge(s, st[i][0], x + 0.7, 1.3, 0.62, i === 3 ? C.accent2 : C.accent1);
      txt(s, st[i][1], { x: x + 0.1, y: 2.0, w: 1.85, h: 0.35, fontSize: 16, bold: true, color: C.text2, align: "center" });
      txt(s, st[i][2], { x: x + 0.12, y: 2.38, w: 1.8, h: 0.75, fontSize: 12, align: "center" });
      if (i < 3) txt(s, "›", { x: x + 2.03, y: 1.95, w: 0.26, h: 0.45, fontSize: 26, bold: true, color: C.accent2, align: "center" });
    }
    bullets(s, ["Assigned shifts count against the weekly cap and the rest rule in the next run.",
      "The fairness objective sees the new hours history.",
      "The four representatives of every role become starting points of the next search.",
      "This is how the earlier version worked when an administrator pressed Assign."], { x: 0.5, y: 3.45, w: 9.0, h: 1.5, fontSize: 14 });
  }

  // ================= Results =================
  section("04", "Results and Analysis", "Four research questions, a worked example and the earlier evaluation", "Results and Analysis");
  {
    const s = content("Experimental Setup", "Results and Analysis");
    card(s, 0.5, 1.0, 4.3, 3.55);
    txt(s, "The main run", { x: 0.7, y: 1.12, w: 3.9, h: 0.35, fontSize: 16, bold: true, color: C.text2 });
    bullets(s, ["Shipped data: 125 workers, 9 roles, 24 tasks", "7 days from Sunday 2026-12-20, seed 42",
      "The 24 tasks became 143 places to fill", "Each role: 50 schedules, 200 generations",
      "13,221 to 23,637 schedules scored per role", "Same settings for 1, 3, 10 and 14 days"], { x: 0.7, y: 1.55, w: 3.95, h: 2.95, fontSize: 13 });
    table(s, [["Role", "Allowed / staff", "Places"],
      ["CLN", "30 / 30", "45"], ["DRV", "18 / 18", "28"], ["ELC", "11 / 12", "3"], ["GRD", "12 / 12", "6"], ["HCT", "5 / 8", "7"],
      ["LAB", "5 / 8", "3"], ["OFA", "7 / 9", "7"], ["PLB", "10 / 10", "9"], ["SEC", "18 / 18", "35"]],
      { x: 5.1, y: 1.0, w: 4.4, colW: [1.2, 1.9, 1.3], fontSize: 12, rowH: 0.355, align: "center" });
    card(s, 0.5, 4.65, 9.0, 0.4, "FCE9D6");
    txt(s, "Each allowed worker gets 0.3 to 1.9 shifts in 7 days, so this data is easy to staff. RQ4 makes one task impossible on purpose.",
      { x: 0.65, y: 4.65, w: 8.7, h: 0.4, fontSize: 12, bold: true, color: C.text2, valign: "middle" });
  }
  {
    const s = content("RQ1: All 24 Tasks at Once", "Results and Analysis");
    const labels = ["Cost", "Fairness", "Preference", "Balanced"];
    const cols = [HEX.accent3, HEX.accent1, HEX.accent2, HEX.dk2];
    const sets = [["Cost f1 (Tk)", [96093.4, 107585.9, 103598.2, 100388.5]], ["Fairness spread f2", [25.48, 13.42, 24.92, 19.14]], ["Mismatch f3", [431, 483, 236, 327]]];
    for (let i = 0; i < 3; i++) {
      s.addChart(pres.charts.BAR, [{ name: sets[i][0], labels, values: sets[i][1] }],
        Object.assign({ x: 0.4 + i * 3.1, y: 1.35, w: 3.0, h: 2.6, barDir: "col", chartColors: cols, showValue: true, dataLabelPosition: "outEnd",
          showTitle: true, title: sets[i][0], showLegend: false, valAxisHidden: true, catAxisHidden: true, valAxisMinVal: 0, dataLabelFormatCode: i === 0 ? "#,##0" : "General" }, chartText));
    }
    txt(s, "7 days from Sunday 2026-12-20, seed 42. The 24 tasks became 143 places to fill.", { x: 0.5, y: 0.98, w: 9.0, h: 0.35, fontSize: 14, italic: true, color: C.accent1 });
    labels.forEach((l, k) => {
      s.addShape(pres.shapes.RECTANGLE, { x: 2.05 + k * 1.6, y: 4.08, w: 0.18, h: 0.18, fill: { color: cols[k] }, line: { color: cols[k], width: 0 } });
      txt(s, l, { x: 2.3 + k * 1.6, y: 4.02, w: 1.3, h: 0.3, fontSize: 12, valign: "middle" });
    });
    caption(s, "Figure 4: The four schedules for 7 days (lower is better on every chart)", 0.5, 4.3, 9.0);
    card(s, 0.5, 4.62, 9.0, 0.36, "FCE9D6");
    txt(s, "Status SOLVED. Every schedule passed the separate check (V = 0).",
      { x: 0.65, y: 4.62, w: 8.7, h: 0.36, fontSize: 12, bold: true, color: C.text2, valign: "middle" });
  }
  {
    const s = content("RQ1: The Price of Each Goal", "Results and Analysis");
    const t = [["Fairness", C.accent1, [["+12.0 %", "cost"], ["−47.3 %", "fairness spread"]]],
      ["Preference", C.accent2, [["+7.8 %", "cost"], ["−45.2 %", "mismatch"]]],
      ["Balanced", C.text2, [["+4.5 %", "cost"], ["24.9 %", "fairer"], ["−24.1 %", "mismatch"]]]];
    for (let i = 0; i < 3; i++) {
      const x = 0.5 + i * 3.05;
      card(s, x, 1.05, 2.85, 3.25);
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x + 0.2, y: 1.2, w: 2.45, h: 0.45, rectRadius: 0.08, fill: { color: t[i][1] }, line: { color: t[i][1], width: 0 } });
      txt(s, t[i][0] + " schedule", { x: x + 0.2, y: 1.2, w: 2.45, h: 0.45, fontSize: 15, bold: true, color: C.background1, align: "center", valign: "middle" });
      t[i][2].forEach((v, j) => {
        txt(s, v[0], { x: x + 0.2, y: 1.85 + j * 0.8, w: 1.45, h: 0.6, fontSize: 24, bold: true, fontFace: "Century Gothic", color: t[i][1], valign: "middle" });
        txt(s, v[1], { x: x + 1.65, y: 1.85 + j * 0.8, w: 1.1, h: 0.6, fontSize: 13, valign: "middle" });
      });
    }
    txt(s, "All compared with the Cost schedule (96,093.4 Tk). The office sees the numbers side by side and chooses which goal matters most.",
      { x: 0.5, y: 4.45, w: 9.0, h: 0.5, fontSize: 14, italic: true, color: C.accent1 });
  }
  {
    const s = content("RQ2: Exactly the Same Method", "Results and Analysis");
    card(s, 0.5, 1.05, 3.2, 3.8);
    txt(s, "5 / 5", { x: 0.5, y: 1.2, w: 3.2, h: 0.9, fontSize: 48, bold: true, fontFace: "Century Gothic", color: C.accent1, align: "center" });
    txt(s, "test cases gave identical schedules and identical f1, f2, f3 in every role, compared with the earlier web version.",
      { x: 0.7, y: 2.15, w: 2.8, h: 1.3, fontSize: 14, align: "center" });
    txt(s, "37 tests pass in all.", { x: 0.7, y: 3.9, w: 2.8, h: 0.4, fontSize: 14, bold: true, color: C.text2, align: "center" });
    txt(s, "So the earlier evaluation of the method (slide \"Earlier Evaluation\") also applies to this program.", { x: 4.0, y: 4.55, w: 5.5, h: 0.4, fontSize: 12, italic: true, color: C.accent1 });
    txt(s, "Cases", { x: 4.0, y: 1.05, w: 5.4, h: 0.35, fontSize: 16, bold: true, color: C.text2 });
    bullets(s, ["1, 3 and 7 days from Sunday 2026-12-20", "7 days from Wednesday 2026-12-23", "A second week planned after week 1 was assigned"],
      { x: 4.0, y: 1.45, w: 5.4, h: 1.1, fontSize: 14 });
    txt(s, "Two weeks in a row", { x: 4.0, y: 2.65, w: 5.4, h: 0.35, fontSize: 16, bold: true, color: C.text2 });
    bullets(s, ["Week 1 assigned SCH-0001: 143 shifts of 61 workers", "Week 2 counted those 143 shifts as already worked",
      "All 9 roles started from 4 remembered schedules", "Week 2 assigned SCH-0002: 143 shifts of 72 workers"],
      { x: 4.0, y: 3.05, w: 5.4, h: 1.5, fontSize: 14 });
  }
  {
    const s = content("RQ3: Run Time", "Results and Analysis");
    s.addChart(pres.charts.BAR, [{ name: "Median run time (s)", labels: ["1 day", "3 days", "7 days", "10 days", "14 days"], values: [40.5, 44.1, 45.4, 49.7, 52.4] }],
      Object.assign({ x: 0.4, y: 1.0, w: 5.6, h: 3.7, barDir: "col", chartColors: [HEX.accent1], showValue: true, dataLabelPosition: "outEnd",
        showTitle: true, title: "Median of three runs, whole task list (s)", showLegend: false, valAxisMinVal: 0, dataLabelFormatCode: "0.0" }, chartText));
    caption(s, "Figure 5: Run time against the number of days", 0.4, 4.7, 5.6);
    card(s, 6.3, 1.05, 3.2, 1.6);
    txt(s, "11.4 ×", { x: 6.3, y: 1.12, w: 1.6, h: 0.7, fontSize: 28, bold: true, fontFace: "Century Gothic", color: C.accent2, align: "center" });
    txt(s, "1.29 ×", { x: 7.9, y: 1.12, w: 1.6, h: 0.7, fontSize: 28, bold: true, fontFace: "Century Gothic", color: C.accent1, align: "center" });
    txt(s, "more places\n(25 → 286)", { x: 6.3, y: 1.85, w: 1.6, h: 0.7, fontSize: 12, align: "center" });
    txt(s, "more time\n(1 → 14 days)", { x: 7.9, y: 1.85, w: 1.6, h: 0.7, fontSize: 12, align: "center" });
    bullets(s, ["Most of the time goes to the 200 generations of each of the 9 roles.", "Single runs varied: one 14-day run took 66.6 s.",
      "Fast enough for an office that plans a week or two at a time."], { x: 6.3, y: 2.9, w: 3.2, h: 2.0, fontSize: 13 });
  }
  {
    const s = content("A Worked Example by Hand", "Results and Analysis");
    txt(s, "Two female-hall washroom tasks need 2 cleaners each on S2. Of 30 cleaners, the rules leave 5 women, so every schedule leaves one out.",
      { x: 0.5, y: 1.0, w: 9.0, h: 0.6, fontSize: 14 });
    table(s, [["Team", "Left out", "f1 (Tk)", "f2", "f3", "Why"],
      ["009, 010, 012, 029", "Salma (014)", { text: "2005.6", options: { bold: true, color: HEX.accent3 } }, "26.77", "17", "She has the highest rate"],
      ["009, 014, 012, 029", "Sultana (010)", "2088.8", { text: "25.30", options: { bold: true, color: HEX.accent1 } }, "19", "Most hours in 8 weeks"],
      ["009, 010, 012, 014", "Tahmina (029)", "2054.4", "29.93", { text: "15", options: { bold: true, color: HEX.accent2 } }, "S2 not preferred; weight 3.0"]],
      { x: 0.5, y: 1.7, w: 9.0, colW: [1.75, 1.55, 0.9, 0.75, 0.6, 3.45], fontSize: 13, rowH: 0.45 });
    caption(s, "Table 2: Three teams scored by hand (V = 0 for all three)", 0.5, 3.6, 9.0);
    card(s, 0.5, 4.0, 9.0, 0.85, "FCE9D6");
    txt(s, "The search found the same answer: its Cost, Fairness and Preference representatives leave out Salma, Sultana and Tahmina.",
      { x: 0.7, y: 4.05, w: 8.6, h: 0.75, fontSize: 14, bold: true, color: C.text2, valign: "middle" });
  }
  {
    const s = content("RQ4: An Impossible Task", "Results and Analysis");
    txt(s, "In a copy of the data, guest house task UT-022 asked for 6 caretakers every day. Only 5 hold the sub-skill, and fewer work weekends.",
      { x: 0.5, y: 1.0, w: 9.0, h: 0.6, fontSize: 14 });
    card(s, 0.5, 1.7, 9.0, 1.15, "1F2A2E");
    txt(s, "UT-022 (HCT): On 2026-12-25, only 4 allowed worker(s)\n  but 6 needed for S2 [HC-1]\n  Smallest change: add 2 more allowed worker(s) or ask for 4 person(s).",
      { x: 0.7, y: 1.8, w: 8.6, h: 0.95, fontSize: 13, fontFace: "Courier New", color: "E8F1EE" });
    table(s, [["Other 23 tasks", "f1 (Tk)", "f2", "f3", "V"], ["Cost", "91886.4", "24.19", "408", "0"], ["Fairness", "102645.3", "13.91", "455", "0"],
      ["Preference", "98822.3", "23.45", "214", "0"], ["Balanced", "96119.9", "18.73", "302", "0"]],
      { x: 0.5, y: 3.05, w: 5.2, colW: [1.6, 1.1, 0.85, 0.85, 0.8], fontSize: 12, rowH: 0.33 });
    bullets(s, ["Found before any search", "Names the blocking rule: HC-1", "Gives the smallest change", "Still schedules the other 23 tasks (status PARTIAL)"],
      { x: 6.0, y: 3.1, w: 3.5, h: 1.8, fontSize: 14 });
  }
  {
    const s = content("Earlier Evaluation", "Results and Analysis");
    const cards = [["Compared with an exact solver", "≥ 0.9888", ["of the exact hypervolume on 5 requests, 30 seeds", "The solver was faster on 4 of 5 small requests"]],
      ["Compared with a penalty method [6]", "0 %", ["of our front members broke a hard rule", "Penalty method: 12.7 to 89.5 %"]],
      ["Fairness over 26 weeks", "30.4 to 86.7 %", ["lower spread of hours than history-blind, look-back [5] and round-robin", "Fewest-hours-first is more even, but costs more"]]];
    for (let i = 0; i < 3; i++) {
      const x = 0.5 + i * 3.05;
      card(s, x, 1.05, 2.85, 3.1);
      txt(s, cards[i][0], { x: x + 0.2, y: 1.15, w: 2.5, h: 0.45, fontSize: 13, bold: true, color: C.text2 });
      txt(s, cards[i][1], { x: x + 0.2, y: 1.6, w: 2.45, h: 0.65, fontSize: i === 2 ? 24 : 32, bold: true, fontFace: "Century Gothic", color: C.accent1, valign: "middle" });
      bullets(s, cards[i][2], { x: x + 0.2, y: 2.4, w: 2.5, h: 1.7, fontSize: 13 });
    }
    txt(s, "Measured earlier with the earlier implementation on a second data set (149 workers). RQ2 shows the program uses the same method.",
      { x: 0.5, y: 4.35, w: 9.0, h: 0.5, fontSize: 12, italic: true, color: C.accent5 });
  }
  {
    const s = content("Comparison with Previous Works", "Results and Analysis");
    const Y = { text: "yes", options: { color: HEX.accent1, bold: true } }, N = { text: "no", options: { color: HEX.accent4 } },
      P = { text: "partly", options: { color: HEX.accent2 } }, D = { text: "n/d", options: { color: HEX.accent5 } };
    const row = (n, a) => [n].concat(a.map((v) => JSON.parse(JSON.stringify(v))));
    table(s, [["Work", "A: front", "B: never breaks rules", "C: fairness over time", "D: explains infeasible", "E: software"],
      row("Xue et al. [4]", [N, N, N, N, D]), row("İşeri et al. [5]", [P, Y, P, N, D]), row("Patel et al. [6]", [Y, N, N, N, D]),
      row("Otero-Caicedo et al. [7]", [Y, P, N, N, Y]), row("Abayomi-Alli et al. [12]", [N, N, N, N, Y]), row("Povéda et al. [15]", [D, D, N, Y, P]),
      row("Meier et al. [16]", [D, D, P, D, Y]),
      [{ text: "This thesis", options: { bold: true, fill: { color: "FCE9D6" } } }].concat([0, 1, 2, 3, 4].map(() => ({ text: "yes", options: { color: HEX.accent1, bold: true, fill: { color: "FCE9D6" } } })))],
      { x: 0.5, y: 1.0, w: 9.0, colW: [2.2, 1.1, 1.5, 1.45, 1.5, 1.25], fontSize: 12, rowH: 0.37, align: "center" });
    txt(s, "No reviewed work has all five. Some are already used in practice. n/d: not described.",
      { x: 0.5, y: 4.78, w: 9.0, h: 0.3, fontSize: 12, italic: true, color: C.accent5 });
  }

  {
    const s = content("What the Results Mean", "Results and Analysis");
    card(s, 0.5, 1.0, 4.35, 3.45);
    txt(s, "What holds", { x: 0.7, y: 1.12, w: 3.9, h: 0.35, fontSize: 17, bold: true, color: C.accent1 });
    bullets(s, ["Every task scheduled at once; no printed schedule breaks a rule", "Same schedules as the earlier implementation, so its evaluation applies",
      "Fronts within 1.12 % of the exact hypervolume", "Lower long-run spread of hours than history-blind, look-back and round-robin"],
      { x: 0.7, y: 1.6, w: 4.0, h: 2.8, fontSize: 14 });
    card(s, 5.15, 1.0, 4.35, 3.45);
    txt(s, "Where it is not best", { x: 5.35, y: 1.12, w: 3.9, h: 0.35, fontSize: 17, bold: true, color: C.accent2 });
    bullets(s, ["Small requests: an exact solver gives the proven front faster", "A weighted-sum genetic algorithm did better on 2 hard scenarios",
      "Fewest-hours-first spreads hours more evenly, at a higher cost", "Local search: no measured gain at equal evaluations"],
      { x: 5.35, y: 1.6, w: 4.0, h: 2.8, fontSize: 14 });
    card(s, 0.5, 4.55, 9.0, 0.48, "FCE9D6");
    txt(s, "The office sees the price of each goal: fairness +12.0 % cost, preference fit +7.8 %, Balanced +4.5 %.",
      { x: 0.65, y: 4.55, w: 8.7, h: 0.48, fontSize: 13, bold: true, color: C.text2, valign: "middle" });
  }

  // ================= Conclusion =================
  pres.addSection({ title: "Conclusion" });
  {
    const s = content("Conclusion", "Conclusion");
    const a = [["RQ1", "All 24 tasks scheduled at once for 1 to 14 days, all SOLVED, V = 0."],
      ["RQ2", "Same schedules as the earlier implementation in all 5 cases."],
      ["RQ3", "Median 40.5 s (1 day) to 52.4 s (14 days) on our laptop."],
      ["RQ4", "Blocking rule HC-1 and the smallest change named; the other 23 tasks scheduled."]];
    for (let i = 0; i < 4; i++) {
      const y = 1.05 + i * 0.72;
      card(s, 0.5, y, 9.0, 0.6);
      txt(s, a[i][0], { x: 0.7, y, w: 0.8, h: 0.6, fontSize: 16, bold: true, color: C.accent2, valign: "middle" });
      txt(s, a[i][1], { x: 1.55, y, w: 7.8, h: 0.6, fontSize: 14, valign: "middle" });
    }
    card(s, 0.5, 3.98, 9.0, 0.95, "FCE9D6");
    txt(s, "An office can plan every task from its own spreadsheets, see the price of each goal, and get schedules that break no rule. Each assigned schedule updates the sheets, so the next period is planned from the new state.",
      { x: 0.7, y: 3.98, w: 8.6, h: 0.95, fontSize: 14, bold: true, color: C.text2, valign: "middle" });
  }
  {
    const s = content("Contributions and Evidence", "Conclusion");
    table(s, [["Claim", "Evidence", "Strength"],
      ["Every task at once, no broken rule", "24 tasks, 1 to 14 days, all SOLVED, each schedule checked", "Strong for this data"],
      ["Same method as the earlier version", "Identical schedules and scores in 5 of 5 cases", "Strong for these cases"],
      ["A run takes about a minute or less", "Median 40.5 to 52.4 s; single runs up to 66.6 s", "Descriptive"],
      ["An impossible task is explained", "UT-022: rule HC-1 and the smallest change", "Strong for this case"],
      ["Fronts close to the exact front", "At least 0.9888 of the exact hypervolume", "Strong for 5 requests"],
      ["Fairer workload over time", "26 rounds, 3 roles, 30 seeds, A12 = 1.00", "Strong for the simulation"]],
      { x: 0.5, y: 1.0, w: 9.0, colW: [3.0, 4.1, 1.9], fontSize: 12, rowH: 0.5 });
    cite(s, "Strong: a test that could have failed and did not. Descriptive: numbers without such a test. Thesis Table 5.1.");
  }
  {
    const s = content("Limitations and Future Work", "Conclusion");
    card(s, 0.5, 1.05, 4.35, 3.6);
    txt(s, "Limitations", { x: 0.7, y: 1.27, w: 3.2, h: 0.4, fontSize: 18, bold: true, color: C.text2 });
    bullets(s, ["The staff is large compared with the tasks", "Fixed shifts and exact demand", "An assigned schedule cannot be undone",
      "The schedule kind is chosen before the run", "Not yet used by office staff"], { x: 0.7, y: 1.95, w: 4.0, h: 2.85, fontSize: 14 });
    card(s, 5.15, 1.05, 4.35, 3.6);
    txt(s, "Future work", { x: 5.35, y: 1.27, w: 3.2, h: 0.4, fontSize: 18, bold: true, color: C.text2 });
    bullets(s, ["A trial with a university office", "A case study on anonymised real rosters", "Drop hours older than eight weeks",
      "Undo an assigned schedule", "An exact solver for small roles"], { x: 5.35, y: 1.95, w: 4.0, h: 2.85, fontSize: 14 });
  }

  // ================= References =================
  pres.addSection({ title: "References" });
  const refs = [
    "[1] E. B. Böðvarsdóttir and T. Stidsen, \"A review of multi-objective optimization methods for personnel rostering problems,\" J. Scheduling, vol. 29, pp. 1–19, 2026.",
    "[2] G. Fuchs, K. Schimmelpfeng and J. O. Brunner, \"A roadmap for integrating fairness in personnel planning and scheduling in hospitals,\" ORDAL, vol. 45, 2025.",
    "[3] N. Cabrera Malik, Heuristic and Exact Methods for Workforce Scheduling and Routing Problems, doctoral thesis, HEC Montréal, 2025.",
    "[4] N. Xue, R. Bai, H. Jin and T. Cui, \"An evolutionary method with shift pattern learning for real-world multi-skilled personnel scheduling,\" Swarm Evol. Comput., vol. 99, 2025.",
    "[5] A. İşeri, H. Güner and A. R. Güner, \"Pareto-optimal workforce scheduling with worker skills and preferences,\" Oper. Res., vol. 25, 2025.",
    "[6] V. Patel, A. Deodhar and D. Birru, \"A multi-objective genetic algorithm for healthcare workforce scheduling,\" MODeM 2025 at ECAI 2025.",
    "[7] R. Otero-Caicedo et al., \"A preventive–reactive approach for nurse scheduling considering absenteeism and nurses' preferences,\" ORHC, vol. 38, 2023.",
    "[8] K. Nurmi, J. Kyngäs and N. Kyngäs, \"Practical recommendations for staff rostering justified by real-world optimization,\" Procedia Comput. Sci., vol. 219, 2023.",
    "[9] B. Deng, \"An improved Honey Badger Algorithm … for solving airline crew rostering problem,\" IEEE Access, vol. 10, 2022.",
    "[10] Q. Feng, X. Su and Q. Li, \"Human resource labor dispatch model using an improved genetic algorithm,\" Soft Comput., vol. 26, 2022.",
    "[11] H. Wu et al., \"Optimization of worker scheduling at logistics depots using genetic algorithms and simulated annealing,\" manuscript, 2024.",
    "[12] A. A. Abayomi-Alli et al., \"Hybrid model of genetic algorithms and tabu search memory for nurse scheduling systems,\" IJSSMET, vol. 13, 2022.",
    "[13] M. Doneda et al., \"Robust personnel rostering: how accurate should absenteeism predictions be?\", arXiv:2406.18119, 2024.",
    "[14] K. Čyras, D. Letsios, R. Misener and F. Toni, \"Argumentation for explainable scheduling,\" arXiv:1811.05437v2, 2019.",
    "[15] G. Povéda et al., \"Trustworthy and explainable decision-making for workforce allocation,\" arXiv:2412.10272v1, 2024.",
    "[16] F. Meier, J. Boeckmann and C. Thielen, \"A general framework for physician rostering using mixed-integer programming and a web-based GUI,\" arXiv:2511.14536, 2025.",
    "[17] K. Deb, A. Pratap, S. Agarwal and T. Meyarivan, \"A fast and elitist multiobjective genetic algorithm: NSGA-II,\" IEEE Trans. Evol. Comput., vol. 6, no. 2, 2002.",
    "[18] K. Deb, \"An efficient constraint handling method for genetic algorithms,\" Comput. Methods Appl. Mech. Eng., vol. 186, 2000.",
    "[19] R. Jain, D.-M. Chiu and W. R. Hawe, \"A quantitative measure of fairness and discrimination for resource allocation,\" DEC TR-301, 1984.",
    "[20] A. Vargha and H. D. Delaney, \"A critique and improvement of the CL common language effect size statistics,\" J. Educ. Behav. Stat., vol. 25, no. 2, 2000.",
    "[21] S. Holm, \"A simple sequentially rejective multiple test procedure,\" Scand. J. Stat., vol. 6, no. 2, 1979.",
    "[22] E. Zitzler and L. Thiele, \"Multiobjective evolutionary algorithms: A comparative case study and the strength Pareto approach,\" IEEE TEVC, vol. 3, no. 4, 1999.",
    "[23] H. W. Kuhn, \"The Hungarian method for the assignment problem,\" Naval Res. Logist. Q., vol. 2, no. 1–2, 1955.",
    "[24] \"The Bangladesh Labour Act, 2006,\" Chapter IX, sections 100 to 111, lawyersnjurists.com, read 3 November 2026."];
  for (let p = 0; p < 3; p++) {
    const s = content("References" + (p ? " (cont.)" : ""), "References");
    s.addText(refs.slice(p * 8, p * 8 + 8).map((r, i) => ({ text: r, options: { breakLine: i < 7, paraSpaceAfter: 6 } })),
      { isTextBox: true, x: 0.5, y: 1.0, w: 9.0, h: 4.15, fontSize: 11, color: C.text1, valign: "top", margin: 0 });
  }

  // ================= Thank you =================
  pres.addSection({ title: "Closing" });
  {
    const s = pres.addSlide({ masterName: "SECTION", sectionTitle: "Closing" });
    s.addText("Thank You", { placeholder: "title" });
    txt(s, "Any Queries?", { x: 0.8, y: 3.35, w: 6, h: 0.6, fontSize: 26, bold: true, fontFace: "Century Gothic", color: C.accent2 });
    txt(s, "Taohiduzzaman Firoz (210232)  ·  Antu Ghosh Shanto (210206)\nCSE Discipline, Khulna University", { x: 0.8, y: 4.15, w: 7.5, h: 0.7, fontSize: 14, color: "D6EAE4" });
    dark.add(slides.length); slides.push(s);
  }

  // Slide numbers in the reference decks' "Slide X of N" form.
  const N = slides.length;
  slides.forEach((s, i) => {
    if (i === 0) return;
    txt(s, `Slide ${i + 1} of ${N}`, { x: 7.9, y: 5.28, w: 1.6, h: 0.25, fontSize: 9, color: dark.has(i) ? "D6EAE4" : C.accent5, align: "right" });
  });

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT, N, "slides");
})().catch((e) => { console.error(e); process.exit(1); });
