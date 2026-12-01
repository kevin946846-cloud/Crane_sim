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

// ===== new contents slide (with glossary band) + 예비 4 glossary =====
{
  const s = pres.addSlide({ masterName: "BLANK" });
  header(s, "목차", "트윈 ARMG 리로케이션 분담", "발표 순서");
  const cols = [["Ⅰ", "연구 배경", [["1-1", "블록과 리로케이션", 3], ["1-2", "선행연구와 차별점", 4]]],
    ["Ⅱ", "연구 방법", [["2-1", "비교 정책과 효과 분해", 5], ["2-2", "시뮬레이터와 계획 모델", 6]]],
    ["Ⅲ", "실험 결과", [["3-1", "트럭 체류 시간", 7], ["3-2", "개선의 원천", 8], ["3-3", "해측 QC 정지", 9], ["3-4", "평균 모형과 변동 모형", 10], ["3-5", "민감도와 처리 용량", 11]]],
    ["Ⅳ", "결론", [["4-1", "결론 및 한계", 12]]]];
  const cw = 2.87, gap = 0.2, x0 = 0.62, y0 = 1.42, ph = 3.0;
  cols.forEach(([r, name, items], k) => {
    const x = x0 + k * (cw + gap);
    rrect(s, x, y0, cw, ph, TINT2, BORDER, 0.04, 1);
    rect(s, x, y0, cw, 0.5, NAVY);
    T(s, [{ text: r + "  ", options: { fontFace: F.XB, fontSize: 16, color: "FFFFFF" } }, { text: "|  " + name, options: { fontFace: F.B, fontSize: 13, color: "FFFFFF" } }],
      { x: x + 0.2, y: y0, w: cw - 0.3, h: 0.5, valign: "middle" });
    items.forEach(([n, t, p], j) => {
      const y = y0 + 0.62 + j * 0.46;
      rrect(s, x + 0.12, y, cw - 0.24, 0.38, "FFFFFF", BORDER, 0.04, 0.75);
      T(s, n, { x: x + 0.22, y, w: 0.42, h: 0.38, fontFace: F.B, fontSize: 10.5, color: NAVY, valign: "middle" });
      T(s, t, { x: x + 0.64, y, w: cw - 1.3, h: 0.38, fontFace: F.M, fontSize: 10.5, color: INK, valign: "middle" });
      T(s, `${p}쪽`, { x: x + cw - 0.68, y, w: 0.46, h: 0.38, fontSize: 9, color: MUTE, align: "right", valign: "middle" });
    });
  });
  // glossary band
  const gy = 4.58, gh = 2.3;
  rrect(s, 0.62, gy, 12.09, gh, "FFFFFF", BORDER, 0.04, 1);
  T(s, "먼저 알아 둘 말", { x: 0.82, y: gy + 0.08, w: 3, h: 0.36, fontFace: F.B, fontSize: 13, color: NAVY, valign: "middle" });
  T(s, "발표 전체에서 이 아홉 개만 알면 됩니다", { x: 7.2, y: gy + 0.08, w: 5.3, h: 0.36, fontSize: 10, color: MUTE, align: "right", valign: "middle" });
  s.addShape(pres.shapes.LINE, { x: 0.77, y: gy + 0.5, w: 11.79, h: 0, line: { color: BORDER, width: 0.75 } });
  const terms = [
    ["해측 YC · 육측 YC", "블록의 바다 쪽 · 트럭 쪽 일을 맡는 크레인 두 대 (같은 레일)"],
    ["리로케이션", "실을(적하) · 꺼낼(반출) 박스 위의 박스를 먼저 옮기는 일"],
    ["분담", "상대 크레인 쪽 리로케이션을 대신 맡아 주는 것"],
    ["QC 정지", "블록이 늦어서 안벽 크레인(QC)이 멈춘 시간"],
    ["트럭 체류", "외부 트럭이 블록에 와서 일이 끝날 때까지 걸린 시간"],
    ["해측 마감", "배 쪽 작업이 늦지 않아야 하는 시각"],
    ["롤링 계획", "앞 60분을 최적화로 계획하고, 일이 생기면 다시 짜는 방식"],
    ["seed", "무작위로 만든 가상의 하루 · 정책끼리 같은 하루로 비교"],
    ["부하", "트럭 물량 배수 (0.9 = 기준, 1.0 = 붐비는 날)"]];
  const tw = 3.93;
  terms.forEach(([t, d], k) => {
    const c = k % 3, r = Math.floor(k / 3);
    const x = 0.82 + c * (tw + 0.05), y = gy + 0.6 + r * 0.55;
    T(s, t, { x, y, w: tw - 0.1, h: 0.24, fontFace: F.B, fontSize: 11, color: NAVY, valign: "middle" });
    T(s, d, { x, y: y + 0.24, w: tw - 0.1, h: 0.26, fontSize: 9.5, color: BODY, valign: "middle" });
  });
  T(s, `2 / ${TOTAL}`, { x: 11.9, y: 7.1, w: 1.0, h: 0.25, fontSize: 9, color: MUTE, align: "right" });
  s.addNotes("발표 순서입니다. 배경 두 장, 방법 두 장, 결과 다섯 장, 그리고 결론입니다. 아래 칸은 발표에 계속 나오는 말 아홉 개입니다. 특히 리로케이션(위에 쌓인 박스를 먼저 치우는 일), 분담(상대 쪽 일을 대신 맡는 것), seed(가상의 하루), 부하(트럭 물량 배수)만 짚고 넘어가겠습니다. (약 25초)");
}
{
  const s = pres.addSlide({ masterName: "BLANK" });
  header(s, "예비4", "예비", "용어 정리");
  T(s, [{ text: "발표에 나오는 말 전체  ", options: { fontFace: F.B, color: NAVY } }, { text: "·  목차의 아홉 개 외에 질문에서 나올 수 있는 말", options: { color: INK } }],
    { x: 0.62, y: 1.3, w: 12.1, h: 0.45, fontSize: 16.5, valign: "middle" });
  const LN2 = { type: "solid", color: BORDER, pt: 0.75 };
  const c = (t, o = {}) => ({ text: t, options: Object.assign({ fontSize: 10.5, color: BODY, valign: "middle", border: [LN2, LN2, LN2, LN2] }, o) });
  const rows = [
    ["양하 · 적하", "배에서 내리기 · 배에 싣기 (해측 작업)", "반입 · 반출", "트럭이 박스를 가져오기 · 가져가기 (육측 작업)"],
    ["AGV", "QC와 블록 사이를 오가는 무인 운반차", "게이트 정보", "트럭이 게이트를 지날 때 미리 아는 것 (4~8분 먼저)"],
    ["간섭 · 안전거리", "두 크레인이 3베이 안으로 가까워지면 안 됨", "ETD", "앞 작업이 끝난 뒤 다음 작업까지 필요한 최소 간격"],
    ["MILP", "정수 변수가 있는 최적화 수식 모형", "MP-ETD+", "Shin & Kim(2026)의 크레인 일정 MILP, 우리가 블록에 맞춰 씀"],
    ["P1 · P2 · P3 · P4", "현행 · 계획+분담 · 규칙+게이트 정보 · 제안", "P2L · P4L", "계획은 하되 분담만 막은 비교군"],
    ["효과 분해", "P4 − P1을 롤링 · 분담 · 게이트 정보 세 조각으로 나눔", "짝 비교", "같은 seed(같은 하루)끼리 정책만 바꿔 뺀 차이"],
    ["95% 신뢰구간", "차이의 범위. 0을 포함하지 않으면 '효과 있음'", "다중 비교 보정 (Holm)", "여러 비교를 동시에 할 때 우연을 막으려 기준을 엄격히"],
    ["평균 모형", "작업시간 · AGV 도착 · 주행 흔들림을 평균으로 고정", "변동 모형", "흔들림을 그대로 넣은 기본 모형"],
    ["처리 용량", "현행 체류 수준을 지키며 받을 수 있는 트럭 물량", "웜업", "빈 블록에서 시작한 영향을 빼려고 버리는 처음 4시간"]];
  s.addTable(rows.map((r) => [c(r[0], { fontFace: F.B, color: NAVY }), c(r[1]), c(r[2], { fontFace: F.B, color: NAVY }), c(r[3])]),
    { x: 0.62, y: 1.95, w: 12.09, colW: [1.75, 4.3, 1.75, 4.29], rowH: 0.5, margin: [0.03, 0.1, 0.03, 0.1] });
  T(s, "예비 4 / 4  ·  질문 대비 (발표 중에는 넘기지 않음)", { x: 8.4, y: 7.1, w: 4.5, h: 0.25, fontSize: 9, color: MUTE, align: "right" });
  s.addNotes("질문 대비용 용어 정리. 목차 장의 아홉 개(해측 · 육측 YC, 리로케이션, 분담, QC 정지, 트럭 체류, 해측 마감, 롤링 계획, seed, 부하)에 더해 질문에서 나올 수 있는 말을 모았다.");
}
(async () => {
  const OUT = "/home/claude/deck3/extra.pptx";
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  require("child_process").execSync(`python3 /home/claude/deck3/fixlang.py "${OUT}" && python3 /home/claude/deck3/fixfont.py "${OUT}"`);
  console.log("written", OUT);
})();
