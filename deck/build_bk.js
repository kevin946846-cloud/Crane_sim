// Final deck v2: layout system follows the compact research-report reference (navy header band with
// section number + title pill, dashed content frame, bordered cards, number tiles, message line on top).
// Figures, red callouts and the cover from v1 are kept.
const pptxgen = require("pptxgenjs");
const fs = require("fs");
const { applyTheme } = require("/root/.claude/skills/synced/a7a55b64-c369-4e83-a559-34f3e4d7c35d_8162e97f-4349-4daf-b5a7-b1aa7d9a8e14/pptx/scripts/apply_theme.js");

const A = JSON.parse(fs.readFileSync("/home/claude/deck3/anchors.json", "utf8"));
const NOTES = JSON.parse(fs.readFileSync("/home/claude/deck3/notes_v1.json", "utf8"));
const IMG = "/home/claude/deck3/img/";
const OUTNAME = process.env.OUT || "/home/claude/deck3/5팀_최종발표.pptx";

const F = { L: "Freesentation 3 Light", R: "Freesentation 4 Regular", M: "Freesentation 5 Medium",
  B: "Freesentation 7 Bold", XB: "Freesentation 8 ExtraBold" };
const NAVY = "1F3A5F", DEEP = "14284B", TITLE2 = "2E4A6B", BORDER = "C5D0DF", TINT = "EDF1F7", TINT2 = "F5F7FA",
  INK = "262626", BODY = "3F4752", MUTE = "7F8794", RED = "D62828", HL = "2F6DB5", FRAME = "AEB8C6",
  ROLL = "2A5FA8", SHARE = "1F3A5F", INFO = "9DB4D3", GREY = "9AA1A9", COVERNAVY = "1F3A5F";
const TOTAL = 13;

const THEME = {
  name: "Team5 Report", headFontFace: F.B, bodyFontFace: F.R,
  colors: { dk1: INK, lt1: "FFFFFF", dk2: NAVY, lt2: TINT, accent1: NAVY, accent2: HL, accent3: SHARE,
    accent4: INFO, accent5: GREY, accent6: RED, hlink: HL, folHlink: "2A5FA8" },
};

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.title = "트윈 ARMG 블록의 리로케이션 분담 롤링 계획";
pres.author = "5팀 김민수 배서현 배준호";
pres.theme = { headFontFace: F.B, bodyFontFace: F.R };
pres.defineSlideMaster({ title: "BLANK", background: { color: "FFFFFF" } });

// ---------------- helpers ----------------
const T = (s, text, o) => s.addText(text, Object.assign({ margin: 0, isTextBox: true, fontFace: F.R, color: BODY, valign: "top" }, o));
const rect = (s, x, y, w, h, fill, line, o = {}) => s.addShape(pres.shapes.RECTANGLE, Object.assign({ x, y, w, h,
  fill: fill ? { color: fill } : { type: "none" }, line: line ? { color: line, width: o.lw || 1 } : { color: "FFFFFF", width: 0 } }, o.extra || {}));
const rrect = (s, x, y, w, h, fill, line, r = 0.06, lw = 1) => s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: r,
  fill: fill ? { color: fill } : { type: "none" }, line: line ? { color: line, width: lw } : { color: "FFFFFF", width: 0 } });
const circleNum = (s, x, y, d, n, col = NAVY, fs = 12) => {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: col }, line: { color: col, width: 0 } });
  T(s, String(n), { x, y, w: d, h: d, fontFace: F.B, fontSize: fs, color: col === INFO ? NAVY : "FFFFFF", align: "center", valign: "middle" });
};
function header(s, num, section, title) {
  rect(s, 0.42, 0.3, 12.49, 0.74, NAVY);
  rect(s, 0.53, 0.39, 0.82, 0.56, null, "FFFFFF", { lw: 1.5 });
  T(s, num, { x: 0.53, y: 0.39, w: 0.82, h: 0.56, fontFace: F.B, fontSize: 15, color: "FFFFFF", align: "center", valign: "middle" });
  rrect(s, 1.45, 0.39, 8.6, 0.56, "FFFFFF", null, 0.08);
  T(s, [{ text: section + "  /  ", options: { fontFace: F.M, color: INK } }, { text: title, options: { fontFace: F.B, color: TITLE2 } }],
    { x: 1.62, y: 0.39, w: 8.3, h: 0.56, fontSize: 19, valign: "middle" });
  T(s, "트윈 ARMG 리로케이션 분담  ·  5팀", { x: 10.25, y: 0.39, w: 2.5, h: 0.56, fontFace: F.M, fontSize: 10, color: BORDER, align: "right", valign: "middle" });
  s.addShape(pres.shapes.RECTANGLE, { x: 0.42, y: 1.2, w: 12.49, h: 5.8, fill: { type: "none" }, line: { color: FRAME, width: 0.75, dashType: "dash" } });
}
function page(no, num, section, title, message) {
  const s = pres.addSlide({ masterName: "BLANK" });
  header(s, num, section, title);
  if (message) T(s, message.map((r) => (typeof r === "string" ? { text: r, options: { fontFace: F.R, color: INK } }
    : { text: r.t, options: { fontFace: F.B, color: NAVY } })), { x: 0.62, y: 1.3, w: 12.1, h: 0.45, fontSize: 16.5, valign: "middle" });
  T(s, `${no} / ${TOTAL}`, { x: 11.9, y: 7.1, w: 1.0, h: 0.25, fontSize: 9, color: MUTE, align: "right" });
  return s;
}
// bordered card with header; returns y where content starts
function card(s, x, y, w, h, head, note, num) {
  rrect(s, x, y, w, h, "FFFFFF", BORDER, 0.05, 1);
  let tx = x + 0.18;
  if (num !== undefined) { circleNum(s, x + 0.16, y + 0.12, 0.34, num); tx = x + 0.6; }
  T(s, head, { x: tx, y: y + 0.1, w: w - (tx - x) - 0.15, h: 0.38, fontFace: F.B, fontSize: 13.5, color: NAVY, valign: "middle" });
  if (note) T(s, note, { x: x + 0.18, y: y + 0.1, w: w - 0.36, h: 0.38, fontSize: 10.5, color: MUTE, align: "right", valign: "middle" });
  s.addShape(pres.shapes.LINE, { x: x + 0.15, y: y + 0.54, w: w - 0.3, h: 0, line: { color: BORDER, width: 0.75 } });
  return y + 0.62;
}
function tile(s, x, y, w, h, big, cap, dark) {
  rrect(s, x, y, w, h, dark ? NAVY : "FFFFFF", dark ? NAVY : BORDER, 0.05, 1);
  T(s, big, { x, y: y + 0.06, w, h: h * 0.5, fontFace: F.XB, fontSize: 21, color: dark ? "FFFFFF" : NAVY, align: "center", valign: "middle" });
  T(s, cap, { x: x + 0.1, y: y + h * 0.56, w: w - 0.2, h: h * 0.42, fontSize: 10.5, color: dark ? "C9D6E8" : MUTE, align: "center", valign: "top" });
}
// numbered finding: circle + bold head + body lines (inside a bordered card)
function finding(s, x, y, w, h, n, head, body, col = NAVY) {
  rrect(s, x, y, w, h, "FFFFFF", BORDER, 0.05, 1);
  circleNum(s, x + 0.16, y + 0.14, 0.34, n, col);
  T(s, head, { x: x + 0.6, y: y + 0.12, w: w - 0.75, h: 0.38, fontFace: F.B, fontSize: 13.5, color: INK, valign: "middle" });
  T(s, body, { x: x + 0.6, y: y + 0.52, w: w - 0.75, h: h - 0.6, fontSize: 11.5, color: BODY, lineSpacingMultiple: 1.12 });
}
const bullets = (arr) => arr.map((t, i) => ({ text: t, options: { bullet: { indent: 12 }, breakLine: i < arr.length - 1, paraSpaceAfter: 5 } }));
const img = (s, f, x, y, w, h) => s.addImage({ path: IMG + f, x, y, w, h });
const at = (ix, iy, iw, ih, f) => [ix + f[0] * iw, iy + f[1] * ih];
const redBox = (s, x, y, w, h) => s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.06, fill: { type: "none" }, line: { color: RED, width: 2 } });
const redText = (s, text, x, y, w, h, align = "left", fill) => T(s, text, { x, y, w, h, fontFace: F.B, fontSize: 11, color: RED, align, valign: "middle",
  fill: fill ? { color: fill } : undefined, margin: fill ? 0.04 : 0 });
const hdr = (t) => ({ text: t, options: { fontFace: F.M, color: "FFFFFF", fill: { color: NAVY }, align: "center", fontSize: 11.5, valign: "middle" } });
const LN = { type: "solid", color: BORDER, pt: 0.75 };

// =====================================================================
// Backup slides (예비): math model, code map, horizon experiment. Not presented; for Q&A.
// =====================================================================
function bpage(k, title, message) {
  const s = pres.addSlide({ masterName: "BLANK" });
  header(s, `예비${k}`, "예비", title);
  T(s, message.map((r) => (typeof r === "string" ? { text: r, options: { fontFace: F.R, color: INK } }
    : { text: r.t, options: { fontFace: F.B, color: NAVY } })), { x: 0.62, y: 1.3, w: 12.1, h: 0.45, fontSize: 16.5, valign: "middle" });
  T(s, `예비 ${k} / 3  ·  질문 대비 (발표 중에는 넘기지 않음)`, { x: 8.4, y: 7.1, w: 4.5, h: 0.25, fontSize: 9, color: MUTE, align: "right" });
  return s;
}
const mono = (t, o = {}) => ({ text: t, options: Object.assign({ fontFace: "Consolas", fontSize: 11.5, color: INK }, o) });

// ---------- 예비 1: math model ----------
{
  const s = bpage(1, "롤링 계획의 수리모형 (MP-ETD+)",
    ["한 번 계획할 때 ", { t: "누가 · 어떤 순서로 · 언제" }, "를 함께 정하고, 간섭은 작업 쌍 사이 최소 간격(ETD)으로 넣는다"]);
  const t1 = card(s, 0.62, 1.85, 4.6, 3.55, "결정변수", "작업 i, j · 크레인 v, w");
  const vars = [["X(i, v)", "작업 i를 크레인 v가 한다 (0/1)"], ["Y(i, j, v)", "같은 크레인 v에서 i가 j보다 먼저 (0/1)"],
    ["Z(i, j)", "간섭할 수 있는 두 작업 중 i가 먼저 (0/1)"], ["Sᵢ", "작업 i의 시작 시각"], ["Fᵢ", "트럭 작업(반입 · 반출)의 흐름시간"], ["uᵢ", "해측 작업의 마감 초과량"]];
  vars.forEach(([v, d], k) => {
    T(s, v, { x: 0.82, y: t1 + 0.05 + k * 0.45, w: 1.2, h: 0.38, fontFace: "Consolas", fontSize: 12, color: NAVY, bold: true, valign: "middle" });
    T(s, d, { x: 2.05, y: t1 + 0.05 + k * 0.45, w: 3.05, h: 0.38, fontSize: 11, color: BODY, valign: "middle" });
  });
  const t2 = card(s, 5.4, 1.85, 7.31, 3.55, "목적식과 제약 (요약)", "실제 식은 docs/model.md 4 · 5절");
  const rows = [
    ["목적", "min  Σ Fᵢ  +  100 · Σ uᵢ", "트럭 흐름시간 합 + 해측 마감 초과 벌점"],
    ["배정", "Σᵥ X(i, v) = 1", "작업마다 크레인 하나 (P2L · P4L은 리로케이션 크레인 제한)"],
    ["같은 크레인", "Sᵢ + hᵢ + 빈 이동 ≤ Sⱼ", "Y(i, j, v) = 1일 때 · 앞 작업 끝 + 이동 후 다음 작업"],
    ["간섭 (ETD)", "Sᵢ + hᵢ + Δ(i, j, v, w) ≤ Sⱼ", "Z = 1, i는 v · j는 w일 때 · Δ를 지키면 내내 3베이 이상"],
    ["시간창", "max(aᵢ, t₀) ≤ Sᵢ ≤ bᵢ + uᵢ", "해측 마감은 넘길 수 있되 벌점"],
    ["선행", "위 리로케이션 → 아래 리로케이션 → 반출 · 적하", "Sᵢ + hᵢ ≤ Sⱼ"],
    ["흐름시간", "Fᵢ ≥ Sᵢ + hᵢ − rᵢ", "rᵢ = 트럭 블록 도착 (P4는 예상 도착)"]];
  rows.forEach(([a, f, d], k) => {
    const y = t2 + 0.02 + k * 0.4;
    T(s, a, { x: 5.58, y, w: 1.1, h: 0.36, fontFace: F.B, fontSize: 11, color: NAVY, valign: "middle" });
    T(s, f, { x: 6.68, y, w: 3.55, h: 0.36, fontFace: "Consolas", fontSize: 10.5, color: INK, valign: "middle", shrinkText: true });
    T(s, d, { x: 10.28, y, w: 2.35, h: 0.36, fontSize: 9.5, color: MUTE, valign: "middle" });
  });
  const t3 = card(s, 0.62, 5.55, 12.09, 1.3, "리로케이션은 목적식에 직접 없다 → 선행관계로 값이 매겨진다");
  T(s, bullets([
    "반출 리로케이션이 늦으면 그 반출의 Fᵢ가 커지고, 적하 리로케이션이 늦으면 그 적하의 uᵢ가 커진다 → 계획이 알아서 미리, 한가한 크레인에게 배정",
    "계획 범위: 해측 작업은 앞 60분, 트럭은 P2 도착 트럭 · P4 주행 중 트럭까지, 최대 40작업 · 진행 중 작업은 고정, 다음 작업 1개는 크레인만 고정",
    "풀이: CP-SAT, 한도 10초 (1초 동안 개선 없으면 정지), 0.1초 단위 정수 · 실행은 배정과 순서만 따른다"]),
  { x: 0.8, y: t3 - 0.02, w: 11.8, h: 0.72, fontSize: 10.5, color: BODY });
  s.addNotes("질문 대비용. 결정변수 6개, 목적은 트럭 흐름시간 합에 해측 마감 초과 100배 벌점. 간섭 제약이 핵심: 두 작업을 다른 크레인이 하고 경로가 겹칠 수 있으면, 먼저 하는 작업이 끝난 뒤 Δ만큼 지나야 다음 작업을 시작할 수 있다. Δ는 KAIST MP-ETD의 ETD이고, 우리는 끝점마다 작업 시간이 달라서 닫힌 식 대신 정확히 계산했다(geometry.etd). 리로케이션은 목적항이 없고 선행관계로만 들어가서, 반출 리로케이션은 반출 흐름시간으로, 적하 리로케이션은 적하 마감 초과로 값이 매겨진다. 테스트에서 작은 예제는 전수 탐색과 최적값이 같다(tests/test_model.py).");
}

// ---------- 예비 2: code map ----------
{
  const s = bpage(2, "코드 지도와 구현 질문",
    ["규칙마다 ", { t: "파일 · 함수 위치" }, "가 정해져 있고, 같은 1초 안의 처리 순서도 고정"]);
  const t1 = card(s, 0.62, 1.85, 4.3, 3.35, "실행 흐름", "src/tarm/");
  const flow = [["generators/scenario.py", "generate()  시나리오 (seed)"], ["plan/layer1.py", "해측 계획 (4시간 MILP)"], ["sim/model.py", "build()  작업 · 트럭 · 작업시간 잡음"],
    ["sim/engine.py", "Simulator.run()  1초 진행"], ["policies/  →  model/mpetd.py", "작업 선택 · 롤링 계획 풀이"], ["metrics.py", "summarize()  성과지표"]];
  flow.forEach(([f, d], k) => {
    const y = t1 + 0.04 + k * 0.42;
    T(s, f, { x: 0.82, y, w: 2.2, h: 0.36, fontFace: "Consolas", fontSize: 10, color: NAVY, bold: true, valign: "middle" });
    T(s, d, { x: 3.0, y, w: 1.85, h: 0.36, fontSize: 9.5, color: BODY, valign: "middle" });
    if (k < flow.length - 1) s.addShape(pres.shapes.LINE, { x: 0.9, y: y + 0.35, w: 0, h: 0.08, line: { color: BORDER, width: 1 } });
  });
  const LN2 = { type: "solid", color: BORDER, pt: 0.75 };
  const c = (t, o = {}) => ({ text: t, options: Object.assign({ fontSize: 10.5, color: BODY, valign: "middle", border: [LN2, LN2, LN2, LN2] }, o) });
  const cf = (t) => c(t, { fontFace: "Consolas", fontSize: 10, color: NAVY });
  const rows = [["1초 안 처리 순서", "sim/engine.py  _tick()"], ["안전거리 3베이 · 밀기", "sim/engine.py  _move(),  geometry.py  delta = 3"],
    ["QC 정지 되먹임", "sim/engine.py  _qc_late()"], ["P1 · P3 규칙", "policies/realtime.py  P1, P3"], ["롤링 재계획 · 고정 구간", "policies/rolling.py  Rolling.replan()"],
    ["분담 금지 (P2L · P4L)", "policies/rolling.py  P2L, P4L"], ["수리모형 · ETD", "model/mpetd.py  solve_cpsat(),  geometry.py  etd()"], ["체류 · QC 정지 계산", "metrics.py  summarize()"]];
  s.addTable([[hdr("규칙"), hdr("위치 (src/tarm/)")], ...rows.map(([a, b]) => [c(a, { fontFace: F.M, color: INK }), cf(b)])],
    { x: 5.1, y: 1.85, w: 7.61, colW: [2.35, 5.26], rowH: 0.37, margin: [0.03, 0.1, 0.03, 0.1] });
  finding(s, 0.62, 5.35, 6.0, 1.5, 1, "도착과 완료가 같은 초에 일어나면?",
    "한 초 안 순서: 정책이 새 정보 확인 → 해측 YC 선택 → 육측 YC 선택\n→ 작업 시작 → 완료 처리 → 이동. t초에 끝나고 t초에 트럭이 오면\nt + 1초에 새 트럭까지 보고 다음 작업을 고른다 (오차 최대 1초)");
  finding(s, 6.71, 5.35, 6.0, 1.5, 2, "평균 체류는 누구를, 어떻게?",
    "측정 48시간 안에 블록에 도착한 트럭 방문 한 건씩\n체류 = 마지막 반입 · 반출이 끝난 시각 − 블록 도착 시각\nseed마다 평균 → 같은 seed끼리 차이로 평균과 95% 구간");
  s.addNotes("질문 대비용. 직접 확인 명령: python tools/verify_handcalc.py (손 계산 11항목), python tools/space_time.py --seed 3 --load 1.0 (두 크레인 위치 그림), python -m pytest -q (테스트). 더 자세한 표와 예상 질문은 docs/code_map.md. 작업 우선순위(이동이 겹칠 때): 해측 작업과 적하 리로케이션 > 트럭 작업 > 반출 리로케이션 > 배경 작업 (sim/model.py PRIORITY). 180초 넘게 막힌 크레인에는 통행 우선권을 줘서 교착을 막는다.");
}

// ---------- 예비 3: horizon experiment ----------
{
  const s = bpage(3, "롤링 앞 구간 60분의 근거",
    ["30 / 45 / 60 / 90분을 직접 비교 → ", { t: "60분이 체류 차이 1분 미만을 만족하는 가장 짧은 범위" }]);
  const t1 = card(s, 0.62, 1.85, 7.0, 3.5, "60분 대비 평균 체류 차이 (분)", "P4 · seed 1~20 · 160회");
  const LN2 = { type: "solid", color: BORDER, pt: 0.75 };
  const c = (t, o = {}) => ({ text: t, options: Object.assign({ fontSize: 12, color: BODY, align: "center", valign: "middle", border: [LN2, LN2, LN2, LN2] }, o) });
  const hl = { fill: { color: "DCE7F5" }, fontFace: F.B, color: NAVY };
  s.addTable([[hdr("앞 구간"), hdr("부하 0.9"), hdr("부하 1.0"), hdr("계획당 작업 수"), hdr("10초 안 최적")],
    [c("30분", { fontFace: F.M }), c("+11.7 ± 4.6 *", { fontFace: F.B, color: RED }), c("+23.2 ± 6.8 *", { fontFace: F.B, color: RED }), c("7.8"), c("99.8%")],
    [c("45분", { fontFace: F.M }), c("+1.7 ± 2.4"), c("+5.7 ± 2.5 *", { fontFace: F.B, color: RED }), c("10.1"), c("99.4%")],
    [c("60분", Object.assign({}, hl)), c("0  (30.3분)", hl), c("0  (39.8분)", hl), c("12.0", hl), c("99.1%", hl)],
    [c("90분", { fontFace: F.M }), c("−1.0 ± 1.0"), c("+0.7 ± 3.0"), c("15.4"), c("92.3%")]],
  { x: 0.8, y: t1 + 0.05, w: 6.64, colW: [1.0, 1.55, 1.55, 1.34, 1.2], rowH: 0.42, margin: [0.03, 0.06, 0.03, 0.06] });
  T(s, "± = 95% 구간, * = 0과 유의하게 다름 · 계획당 작업 수 · 최적 비율은 부하 0.9 기준 (부하 1.0에서 90분은 최적 85.7%)",
    { x: 0.8, y: t1 + 2.25, w: 6.64, h: 0.4, fontSize: 9.5, color: MUTE });
  finding(s, 7.81, 1.85, 4.9, 1.1, 1, "판단 기준은 실행 전에 정함", "두 부하 모두 60분 대비 체류 차이 1분 미만이면 \"충분\",\n그중 가장 짧은 범위 · QC 정지는 보조 지표");
  finding(s, 7.81, 3.05, 4.9, 1.1, 2, "짧으면 계획이 덜 본다", "30분: 해측 작업 3.0개만 계획에 들어오고, 기다리는\n트럭이 범위 밖으로 밀린 계획 52% (부하 1.0, 60분 18%)");
  finding(s, 7.81, 4.25, 4.9, 1.1, 3, "길어도 나아지지 않는다", "90분: 체류 개선 없음, 풀이 시간 약 5배,\n10초 안 최적 비율 92% · 86%로 하락");
  const t2 = card(s, 0.62, 5.5, 12.09, 1.35, "선행연구와 같은 방향");
  T(s, bullets([
    "Kim 외(2021): 같은 연구실 점수함수 배차에서 앞 구간 30 → 60분일 때 트럭 대기 감소, 90분은 다시 나빠짐",
    "Park 외(2010): 지역 탐색이라 실시간 계산 제약 때문에 15분 · 우리는 CP-SAT로 60분 · 계획당 평균 12작업, 40작업 상한에 닿은 계획 0%"]),
  { x: 0.8, y: t2 - 0.02, w: 11.8, h: 0.66, fontSize: 10.5, color: BODY });
  s.addNotes("질문 대비용. reports/2026-11-26_horizon. 60분은 최적값이 아니라 충분한 가장 짧은 범위다. 30분과 45분은 부하 1.0에서 체류가 유의하게 늘고(+23.2, +5.7분), 90분은 이득이 없으며 계산만 무거워진다. QC 정지와 해측 마감 초과는 30분 · 부하 1.0의 마감 초과(+6.5건) 외에는 차이가 없었다. 재계획 주기(사건형 · 5분 · 10분)는 이전 실험에서 차이가 없었다. 가상 데이터 기준.");
}

(async () => {
  const OUT = process.env.OUT || "/home/claude/deck3/backup.pptx";
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  require("child_process").execSync(`python3 /home/claude/deck3/fixlang.py "${OUT}" && python3 /home/claude/deck3/fixfont.py "${OUT}"`);
  console.log("written", OUT);
})();
