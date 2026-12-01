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
// 1 / 13. Cover (kept from v1: white with a navy panel on the right)
// =====================================================================
function coverLike(main, sub, team, isEnd) {
  const s = pres.addSlide({ masterName: "BLANK" });
  rect(s, 8.1, 0, 5.233, 7.5, COVERNAVY);
  s.addImage({ path: IMG + "cover_C.png", x: 8.42, y: 0.45, w: 4.6, h: 6.6 });
  if (!isEnd) {
    T(s, "시뮬레이션 텀프로젝트   |   최종 발표", { x: 0.85, y: 1.75, w: 7, h: 0.35, fontFace: F.M, fontSize: 13.5, color: HL });
    T(s, main, { x: 0.85, y: 2.2, w: 7.1, h: 1.6, fontFace: F.XB, fontSize: 38, color: COVERNAVY, lineSpacingMultiple: 1.05 });
    T(s, sub, { x: 0.85, y: 4.0, w: 7.0, h: 0.75, fontSize: 16, color: BODY, lineSpacingMultiple: 1.15 });
  } else {
    T(s, main, { x: 0.85, y: 2.6, w: 7.1, h: 1.0, fontFace: F.XB, fontSize: 44, color: COVERNAVY });
    T(s, sub, { x: 0.85, y: 3.65, w: 7.1, h: 0.5, fontSize: 20, color: BODY });
  }
  s.addShape(pres.shapes.LINE, { x: 0.85, y: 5.15, w: 6.6, h: 0, line: { color: BORDER, width: 1 } });
  T(s, team, { x: 0.85, y: 5.3, w: 7, h: 0.35, fontFace: F.B, fontSize: isEnd ? 14 : 15, color: INK });
  return s;
}
coverLike("트윈 ARMG 블록의\n리로케이션 분담 롤링 계획", "해측 마감을 지키면서 두 크레인이 리로케이션을 나눠 맡으면\n트럭 체류와 QC 정지는 어떻게 달라지는가",
  "5팀   김민수 · 배서현 · 배준호").addNotes(NOTES[0]);

// =====================================================================
// 2. Contents
// =====================================================================
{
  const s = pres.addSlide({ masterName: "BLANK" });
  header(s, "목차", "트윈 ARMG 리로케이션 분담", "발표 순서");
  const cols = [["Ⅰ", "연구 배경", [["1-1", "트윈 ARMG 블록과 리로케이션", 3], ["1-2", "선행연구와 차별점", 4]]],
    ["Ⅱ", "연구 방법", [["2-1", "비교 정책과 효과 분해", 5], ["2-2", "시뮬레이터와 계획 모델", 6]]],
    ["Ⅲ", "실험 결과", [["3-1", "트럭 체류 시간", 7], ["3-2", "개선의 원천", 8], ["3-3", "해측 QC 정지", 9], ["3-4", "평균 모형과 변동 모형", 10], ["3-5", "민감도와 처리 용량", 11]]],
    ["Ⅳ", "결론", [["4-1", "결론 및 한계", 12]]]];
  const cw = 2.87, gap = 0.2, x0 = 0.62, y0 = 1.45;
  cols.forEach(([r, name, items], k) => {
    const x = x0 + k * (cw + gap);
    rrect(s, x, y0, cw, 5.3, TINT2, BORDER, 0.04, 1);
    rect(s, x, y0, cw, 0.62, NAVY);
    T(s, [{ text: r + "  ", options: { fontFace: F.XB, fontSize: 18, color: "FFFFFF" } }, { text: "|  " + name, options: { fontFace: F.B, fontSize: 14, color: "FFFFFF" } }],
      { x: x + 0.2, y: y0, w: cw - 0.3, h: 0.62, valign: "middle" });
    items.forEach(([n, t, p], j) => {
      const y = y0 + 0.82 + j * 0.86;
      rrect(s, x + 0.15, y, cw - 0.3, 0.7, "FFFFFF", BORDER, 0.04, 0.75);
      T(s, n, { x: x + 0.28, y: y + 0.07, w: 0.8, h: 0.26, fontFace: F.B, fontSize: 11, color: NAVY });
      T(s, `${p}쪽`, { x: x + cw - 1.1, y: y + 0.07, w: 0.8, h: 0.26, fontSize: 10, color: MUTE, align: "right" });
      T(s, t, { x: x + 0.28, y: y + 0.35, w: cw - 0.55, h: 0.28, fontFace: F.M, fontSize: 12, color: INK });
    });
  });
  T(s, `2 / ${TOTAL}`, { x: 11.9, y: 7.1, w: 1.0, h: 0.25, fontSize: 9, color: MUTE, align: "right" });
  s.addNotes("발표 순서입니다. 배경 두 장, 방법 두 장, 결과 다섯 장, 그리고 결론입니다. (약 10초)");
}

// =====================================================================
// 3. 1-1 Block and relocation
// =====================================================================
{
  const s = page(3, "1-1", "연구 배경", "트윈 ARMG 블록과 리로케이션",
    ["수직 배치 블록, 같은 레일 위 크레인 두 대  ·  ", { t: "적하 · 반출 리로케이션은 지금 각 크레인이 따로, 그때그때 처리" }]);
  card(s, 0.62, 1.85, 3.95, 5.0, "블록 구조", "수직 배치");
  const zx = 1.62, zw = 1.95, bx = 1.95, bw = 1.3, sy = 2.55, sh = 0.4, by0 = 3.08, by1 = 6.0, ly = 6.13;
  rect(s, zx, sy, zw, sh, "E6ECF4", "C9D4E3", { lw: 0.75 });
  T(s, [{ text: "해측  ", options: { fontFace: F.B, fontSize: 12, color: NAVY } }, { text: "QC · AGV", options: { fontSize: 11, color: BODY } }],
    { x: zx, y: sy, w: zw, h: sh, align: "center", valign: "middle" });
  rect(s, zx, ly, zw, sh, "F3F4F6", "D5D9DE", { lw: 0.75 });
  T(s, [{ text: "육측  ", options: { fontFace: F.B, fontSize: 12, color: "5D6672" } }, { text: "외부 트럭", options: { fontSize: 11, color: BODY } }],
    { x: zx, y: ly, w: zw, h: sh, align: "center", valign: "middle" });
  rect(s, bx, by0, bw, by1 - by0, "F7F8FA", "AEB6C1");
  const shades = ["C9D4E2", "B4C3D6", "DCE3EC", "A7B8CE"], nc = 16, chh = (by1 - by0 - 0.1) / nc, cww = (bw - 0.1) / 4;
  for (let i = 0; i < nc; i++) for (let r = 0; r < 4; r++) {
    if ((i * 7 + r * 3) % 11 === 0) continue;
    rect(s, bx + 0.05 + r * cww + 0.012, by0 + 0.05 + i * chh + 0.01, cww - 0.024, chh - 0.02, shades[(i * 3 + r * 5) % 4]);
  }
  T(s, "베이 1", { x: bx + bw + 0.06, y: by0, w: 0.6, h: 0.2, fontSize: 9, color: MUTE });
  T(s, "베이 40", { x: bx + bw + 0.06, y: by1 - 0.2, w: 0.6, h: 0.2, fontSize: 9, color: MUTE });
  const crane = (cy, label, job, col) => {
    rect(s, bx - 0.1, cy, bw + 0.2, 0.3, null, col, { lw: 2.5 });
    rect(s, bx + bw / 2 - 0.09, cy + 0.06, 0.18, 0.18, "C9D6E8", col);
    T(s, [{ text: label, options: { fontFace: F.B, fontSize: 12, color: col, breakLine: true } }, { text: job, options: { fontSize: 9, color: MUTE } }],
      { x: 0.66, y: cy - 0.22, w: bx - 0.78, h: 0.74, align: "right", valign: "middle" });
  };
  crane(3.62, "해측 YC", "양하 · 적하\n적하 리로케이션", NAVY);
  crane(5.15, "육측 YC", "반입 · 반출\n반출 리로케이션", "5D6672");
  s.addShape(pres.shapes.LINE, { x: bx + bw + 0.28, y: 3.98, w: 0, h: 1.1, line: { color: RED, width: 1.5, beginArrowType: "triangle", endArrowType: "triangle" } });
  redText(s, "같은 레일\n서로 지나칠\n수 없음 ·\n3베이 이상", bx + bw + 0.36, 3.98, 0.95, 1.1);

  const cx = 4.77, cw = 7.94, ch = 1.22, cys = [1.85, 3.17, 4.49];
  const info = [["해측 작업 (양하 · 적하)", "QC 계획으로 미리 알 수 있다\n늦으면 QC가 멈춘다 → 비용이 크다"],
    ["육측 작업 (반입 · 반출)", "트럭이 게이트 · 블록에 와야 안다\n늦으면 트럭 체류가 늘어난다"],
    ["리로케이션 (적하 · 반출)", "실을 · 꺼낼 박스 위 박스를 먼저 옮긴다\n적하는 해측 YC, 반출은 육측 YC 혼자 그때그때"]];
  info.forEach(([h, b], k) => finding(s, cx, cys[k], cw, ch, k + 1, h, b));
  { const x = cx + 5.4, y = cys[0] + 0.3;
    s.addShape(pres.shapes.LINE, { x, y: y + 0.72, w: 2.2, h: 0, line: { color: MUTE, width: 1, endArrowType: "triangle" } });
    T(s, "시간", { x: x + 1.85, y: y + 0.76, w: 0.5, h: 0.18, fontSize: 9, color: MUTE });
    rect(s, x + 0.05, y + 0.3, 0.6, 0.32, "9FB3CC");
    s.addShape(pres.shapes.RECTANGLE, { x: x + 0.72, y: y + 0.3, w: 0.55, h: 0.32, fill: { color: "FCE3E3" }, line: { color: RED, width: 1.25, dashType: "dash" } });
    T(s, "QC 정지", { x: x + 0.6, y: y + 0.03, w: 0.8, h: 0.22, fontFace: F.B, fontSize: 10, color: RED, align: "center" });
    rect(s, x + 1.34, y + 0.3, 0.7, 0.32, "9FB3CC"); }
  { const x = cx + 5.25, y = cys[1] + 0.38;
    for (let i = 0; i < 4; i++) { const tx = x + i * 0.64; rect(s, tx, y, 0.12, 0.28, "C9CED5"); rect(s, tx + 0.14, y, 0.4, 0.28, i === 0 ? "7F8794" : "DDE1E6"); }
    T(s, "기다리는 트럭", { x, y: y + 0.36, w: 2.5, h: 0.2, fontSize: 9.5, color: MUTE, align: "center" }); }
  { const x = cx + 6.15, y = cys[2] + 0.4, w = 0.38, h = 0.22;
    const box = (bx2, by2, f, l) => rect(s, bx2, by2, w, h, f, l, { lw: 1.25 });
    box(x, y, "B4C3D6", "FFFFFF"); box(x, y + h, "B4C3D6", "FFFFFF"); box(x, y + 2 * h, "FFFFFF", RED);
    box(x + 0.45, y + 2 * h, "C9D4E2", "FFFFFF"); box(x + 0.9, y + h, "C9D4E2", "FFFFFF"); box(x + 0.9, y + 2 * h, "C9D4E2", "FFFFFF");
    T(s, "대상 박스", { x: x - 0.9, y: y + 2 * h, w: 0.85, h, fontFace: F.B, fontSize: 9.5, color: RED, align: "right", valign: "middle" });
    s.addShape(pres.shapes.CURVED_DOWN_ARROW, { x: x + 0.18, y: y - 0.3, w: 0.9, h: 0.28, fill: { color: "8A929B" }, line: { color: "8A929B", width: 0 } }); }
  rrect(s, cx, 5.83, cw, 1.02, DEEP, DEEP, 0.05);
  T(s, [{ text: "연구 질문", options: { fontFace: F.B, fontSize: 12.5, color: "8FB4E0", breakLine: true } },
    { text: "두 크레인이 적하 · 반출 리로케이션을 미리, 나눠 맡도록 롤링 계획하면 해측 QC 정지와 육측 트럭 체류는 얼마나 줄고, 그 이득은 어디서 오는가", options: { fontFace: F.M, fontSize: 12.5, color: "FFFFFF" } }],
  { x: cx + 0.25, y: 5.9, w: cw - 0.5, h: 0.88, valign: "middle", lineSpacingMultiple: 1.1 });
  s.addNotes(NOTES[1]);
}

// =====================================================================
// 4. 1-2 Literature
// =====================================================================
{
  const s = page(4, "1-2", "연구 배경", "선행연구와 차별점",
    ["분담 · 재계획 아이디어는 Park 외(2010)와 같다  ·  ", { t: "차이는 간섭을 넣은 MILP 롤링과 효과 분해" }]);
  rrect(s, 0.62, 1.85, 12.09, 0.42, TINT, null, 0.04);
  T(s, [{ text: "모형 분류   ", options: { fontFace: F.B, color: NAVY } }, { text: "간섭이 있는 크레인 스케줄링 (Boysen, Briskorn, Meisel 2017 분류)  +  트럭이 계속 들어오는 동적 문제", options: { color: INK } }],
    { x: 0.82, y: 1.85, w: 11.7, h: 0.42, fontSize: 12.5, valign: "middle" });
  const bd = (t, o = {}) => ({ text: t, options: Object.assign({ fontFace: F.R, color: BODY, fontSize: 11.5, valign: "middle", border: [LN, LN, LN, LN] }, o) });
  const nm = (t) => bd(t, { fontFace: F.B, color: INK, fill: { color: TINT2 } });
  s.addTable([
    [hdr("연구"), hdr("다룬 내용"), hdr("본 연구와의 관계")],
    [nm("Park, Choe, Ok, Ryu (2010)\nOR Spectrum"), bd("트윈 RMG. 재취급을 독립 작업으로 두고 두 크레인이 분담,\n작업이 끝날 때마다 앞 구간을 다시 계획 (휴리스틱 · 지역 탐색)"), bd("가장 가까운 연구 · 분담과 재계획 아이디어가 같다", { color: NAVY, fontFace: F.B })],
    [nm("Kim, Hong, Yang, Ryu (2021)\nApplied Sciences"), bd("Choe 외(2015) 방식을 앞 30분 · 재계획 15분으로 재현 (계산 한계)\n앞 구간 30 → 60분에서 성과 개선, 블록 도착 트럭만 계획"), bd("롤링 앞 구간 설정의 근거\n(MILP가 아닌 점수함수 배차 기준)")],
    [nm("Shin & Kim (KAIST, 투고 중)"), bd("MP-ETD: 두 크레인 간섭을 작업 쌍 사이\n최소 시간 간격(ETD)으로 선형화한 MILP"), bd("계획 모델의 바탕")],
  ], { x: 0.62, y: 2.42, w: 12.09, colW: [3.0, 5.6, 3.49], rowH: [0.36, 0.62, 0.58, 0.58], margin: [0.04, 0.12, 0.04, 0.12] });
  T(s, "본 연구에서 다른 점", { x: 0.62, y: 4.85, w: 4, h: 0.32, fontFace: F.B, fontSize: 13.5, color: NAVY, valign: "middle" });
  const diffs = [["ETD 기반 MILP 롤링", "누가 · 어떤 순서로 · 언제를\n간섭 없이 함께 결정"], ["QC 정지까지 시뮬레이션", "해측 마감 · AGV 대기 되먹임,\n육측과 해측을 같이 평가"],
    ["효과 분해", "롤링 · 분담 · 게이트 정보를\n짝지은 비교로 분리"], ["평균 대 변동 모형", "어느 변동이 결과를\n바꾸는지 확인"]];
  diffs.forEach(([h, b], k) => {
    const x = 0.62 + k * 3.07;
    rrect(s, x, 5.25, 2.9, 1.2, "FFFFFF", BORDER, 0.05);
    circleNum(s, x + 0.16, 5.36, 0.34, k + 1);
    T(s, h, { x: x + 0.6, y: 5.33, w: 2.2, h: 0.38, fontFace: F.B, fontSize: 13, color: INK, valign: "middle" });
    rrect(s, x + 0.15, 5.78, 2.6, 0.56, TINT, null, 0.04);
    T(s, b, { x: x + 0.25, y: 5.79, w: 2.45, h: 0.54, fontSize: 10.5, color: BODY, valign: "middle", align: "center" });
  });
  T(s, "Park 외(2010): 우리와 같은 수직 배치 블록, 앞 구간 15분 고정, 간섭은 우선순위 규칙과 시뮬레이션으로 처리 (MILP 아님)", { x: 0.62, y: 6.6, w: 11, h: 0.22, fontSize: 9.5, color: MUTE });
  s.addNotes(NOTES[2]);
}

// =====================================================================
// 5. 2-1 Policies and decomposition
// =====================================================================
{
  const s = page(5, "2-1", "연구 방법", "비교 정책과 효과 분해",
    ["같은 seed(같은 하루)에서 정책만 바꿔 짝지어 비교  →  ", { t: "세 효과를 더하면 정확히 P4 − P1" }]);
  const top = card(s, 0.62, 1.85, 5.65, 4.4, "비교 정책  2 × 2", "P1 현행 · P4 제안");
  const mx = 2.15, my = 3.0, cw = 1.95, ch = 1.1;
  T(s, "크레인 운영 방식 →", { x: mx, y: top + 0.02, w: 2 * cw + 0.08, h: 0.24, fontSize: 10, color: MUTE, align: "center" });
  ["실시간 규칙", "롤링 계획 + 분담"].forEach((t, k) => T(s, t, { x: mx + k * (cw + 0.08), y: top + 0.3, w: cw, h: 0.3, fontFace: F.B, fontSize: 12.5, color: INK, align: "center" }));
  T(s, "트럭 정보\n시점 ↓", { x: 0.75, y: top + 0.08, w: 1.3, h: 0.5, fontSize: 10, color: MUTE, align: "center" });
  ["블록\n도착 시", "게이트\n통과 시"].forEach((t, k) => T(s, t, { x: 0.8, y: my + k * (ch + 0.08), w: 1.2, h: ch, fontFace: F.B, fontSize: 12.5, color: INK, align: "center", valign: "middle" }));
  const cell = (r, c, name, desc, fill, col, dcol) => {
    const x = mx + c * (cw + 0.08), y = my + r * (ch + 0.08);
    rect(s, x, y, cw, ch, fill);
    T(s, [{ text: name, options: { fontFace: F.XB, fontSize: 21, color: col, breakLine: true } }, { text: desc, options: { fontFace: F.M, fontSize: 11, color: dcol } }],
      { x, y, w: cw, h: ch, align: "center", valign: "middle" });
  };
  cell(0, 0, "P1", "현행", TINT, "5D6672", MUTE);
  cell(0, 1, "P2", "계획 + 분담", "DCE7F5", ROLL, ROLL);
  cell(1, 0, "P3", "규칙 + 게이트 정보", TINT, "5D6672", MUTE);
  cell(1, 1, "P4", "제안", NAVY, "FFFFFF", "C9D8EE");
  T(s, [{ text: "P2L · P4L  ", options: { fontFace: F.B, color: INK } }, { text: "롤링 계획은 하되 분담만 막은 비교군", options: { color: BODY, breakLine: true } }, { text: "적하 리로케이션은 해측 YC만, 반출 리로케이션은 육측 YC만", options: { color: MUTE, fontSize: 10.5 } }],
    { x: 0.8, y: 5.45, w: 5.3, h: 0.6, fontSize: 11.5, valign: "middle" });

  const t2 = card(s, 6.45, 1.85, 6.26, 4.4, "P4 − P1  =  세 효과의 합", "같은 seed끼리 뺀 값");
  const comps = [["롤링 계획 효과", "P2L − P1", "규칙 대신 MILP로 순서와 배정을 다시 짠 효과", ROLL],
    ["리로케이션 분담 효과", "P2 − P2L", "두 크레인이 적하 · 반출 리로케이션을 서로 맡도록 허용한 효과", SHARE],
    ["게이트 정보 효과", "P4 − P2", "트럭을 게이트에서 몇 분(4~8분) 먼저 안 효과", INFO]];
  comps.forEach(([h, f, d, c], k) => {
    const y = t2 + 0.08 + k * 1.2;
    rrect(s, 6.62, y, 5.92, 1.05, TINT2, BORDER, 0.04, 0.75);
    circleNum(s, 6.78, y + 0.33, 0.4, k + 1, c, 13);
    T(s, h, { x: 7.35, y: y + 0.12, w: 3.0, h: 0.36, fontFace: F.B, fontSize: 13.5, color: INK, valign: "middle" });
    T(s, f, { x: 10.3, y: y + 0.12, w: 2.05, h: 0.36, fontFace: F.B, fontSize: 13, color: c === INFO ? MUTE : c, align: "right", valign: "middle" });
    T(s, d, { x: 7.35, y: y + 0.55, w: 5.0, h: 0.34, fontSize: 11.5, color: BODY, valign: "middle" });
  });
  rrect(s, 0.62, 6.38, 12.09, 0.47, TINT, null, 0.04);
  T(s, [{ text: "성과 지표   ", options: { fontFace: F.B, color: NAVY } }, { text: "육측 트럭 평균 체류 (블록 도착 → 마지막 작업 끝)   ·   해측 QC 정지 시간   ·   해측 마감 초과 건수", options: { color: INK } }],
    { x: 0.82, y: 6.38, w: 11.7, h: 0.47, fontSize: 12.5, valign: "middle" });
  s.addNotes(NOTES[3]);
}

// =====================================================================
// 6. 2-2 Simulator and model
// =====================================================================
{
  const s = page(6, "2-2", "연구 방법", "시뮬레이터와 계획 모델",
    ["1초 단위 시뮬레이터 안에서 ", { t: "사건마다 MILP 롤링 계획을 다시 풀고" }, ", 540번 돌려 짝지어 비교"]);
  const top = card(s, 0.62, 1.85, 12.09, 2.75, "실행 흐름", "seed 하나 = 하루치 시나리오");
  const steps = [["시나리오 생성", "선박 · 트럭 도착\n리로케이션 수"], ["해측 계획", "4시간 묶음 MILP\n(SCIP)"], ["1초 단위 진행", "이동 · 간섭 · 작업\nQC 정지 되먹임"], ["성과 지표", "체류 · QC 정지\n마감 초과"]];
  const cx = [1.95, 4.95, 7.95, 10.95], d = 1.28, cy = top + 0.05;
  steps.forEach(([h, b], k) => {
    s.addShape(pres.shapes.OVAL, { x: cx[k] - d / 2, y: cy, w: d, h: d, fill: { color: "FFFFFF" }, line: { color: NAVY, width: 2.25 } });
    T(s, [{ text: h, options: { fontFace: F.B, fontSize: 12, color: NAVY, breakLine: true } }, { text: b, options: { fontSize: 9.5, color: BODY } }],
      { x: cx[k] - d / 2 + 0.06, y: cy + 0.1, w: d - 0.12, h: d - 0.2, align: "center", valign: "middle" });
    if (k < 3) s.addShape(pres.shapes.LINE, { x: cx[k] + d / 2 + 0.12, y: cy + d / 2, w: cx[k + 1] - cx[k] - d - 0.24, h: 0, line: { color: NAVY, width: 2, dashType: "sysDot", endArrowType: "triangle" } });
  });
  const py = cy + d + 0.27;
  rrect(s, 5.55, py, 4.8, 0.4, NAVY, NAVY, 0.2);
  T(s, [{ text: "롤링 재계획  ", options: { fontFace: F.B, color: "FFFFFF" } }, { text: "MP-ETD+ · 사건 발생 + 늦어도 5분마다", options: { color: "C9D8EE" } }],
    { x: 5.55, y: py, w: 4.8, h: 0.4, fontSize: 11, align: "center", valign: "middle" });
  s.addShape(pres.shapes.LINE, { x: 7.8, y: cy + d + 0.03, w: 0, h: 0.21, line: { color: NAVY, width: 1.25, endArrowType: "triangle" } });
  s.addShape(pres.shapes.LINE, { x: 8.1, y: cy + d + 0.03, w: 0, h: 0.21, line: { color: NAVY, width: 1.25, beginArrowType: "triangle" } });
  T(s, "상태", { x: 7.15, y: cy + d + 0.03, w: 0.6, h: 0.2, fontSize: 9, color: MUTE, align: "right" });
  T(s, "배정 · 순서", { x: 8.18, y: cy + d + 0.03, w: 1.0, h: 0.2, fontSize: 9, color: MUTE });

  const t1 = card(s, 0.62, 4.75, 5.95, 2.1, "계획 모델  MP-ETD+ (CP-SAT)");
  T(s, bullets(["목적: 트럭 흐름시간 합 + 100 × 해측 마감 초과", "간섭: 두 작업 사이 최소 시간 간격(ETD)으로 선형화",
    "롤링: 앞 60분 · 최대 40작업, 진행 중 · 다음 작업 고정", "실행은 배정 · 순서만 따름 (계획 시각까지 지키면 +9.1 / +23.4분)"]),
  { x: 0.8, y: t1 + 0.04, w: 5.65, h: 1.4, fontSize: 11.5, color: BODY });
  const t2 = card(s, 6.76, 4.75, 5.95, 2.1, "실험 설계 · 검증", "가상 데이터");
  T(s, bullets(["seed 30 × 정책 6 × 부하 3 (0.75 / 0.9 기준 / 1.0) = 540회", "웜업 4시간 + 측정 48시간, 공통 난수 · 짝지은 비교 · Holm 보정",
    "손 계산 11항목 초 단위 일치, 리틀의 법칙 L = λW 1% 안", "입력은 집계 분포 + 잡음으로 다시 만든 값 → 정책 간 비교로 해석"]),
  { x: 6.94, y: t2 + 0.04, w: 5.65, h: 1.4, fontSize: 11.5, color: BODY });
  s.addNotes(NOTES[4]);
}

// =====================================================================
// 7. 3-1 Dwell
// =====================================================================
{
  const s = page(7, "3-1", "실험 결과", "트럭 체류 시간",
    ["P4는 ", { t: "모든 부하, 30개 seed 전부" }, "에서 체류를 줄였다  ·  부하 0.9  ", { t: "56.6 → 29.6분 (−27분)" }]);
  const top = card(s, 0.62, 1.85, 7.95, 5.0, "seed별 P1 → P4", "점 하나 = seed 하나 (무작위로 뽑은 하루)");
  const ix = 0.8, iy = top - 0.02, iw = 7.6, ih = 4.3;
  img(s, "f1_dumbbell.png", ix, iy, iw, ih);
  const t = A.dumbbell_top, a4 = at(ix, iy, iw, ih, t.p4), a1 = at(ix, iy, iw, ih, t.p1);
  redBox(s, a4[0] - 0.28, a4[1] - 0.11, a1[0] - a4[0] + 0.46, 0.22);
  s.addShape(pres.shapes.LINE, { x: a1[0] - 0.33, y: a1[1] + 0.11, w: 0, h: 2.2, line: { color: RED, width: 1.25 } });
  redText(s, `seed ${t.seed} (가장 붐빈 날)\nP1 ${t.v1}분 → P4 ${t.v4}분`, a1[0] - 2.05, a1[1] + 2.33, 1.95, 0.5, "right", "FFFFFF");

  const t2 = card(s, 8.77, 1.85, 3.94, 3.0, "평균 체류 (분)", "seed 30");
  const row = (n, v, hi) => [n, ...v].map((x, i) => ({ text: x, options: { fontFace: hi ? F.B : (i ? F.R : F.M),
    color: hi ? NAVY : (n.startsWith("P1") ? "5D6672" : BODY), align: i ? "center" : "left", fontSize: 11.5, border: [LN, LN, LN, LN], fill: { color: hi ? "DCE7F5" : "FFFFFF" } } }));
  s.addTable([[hdr("정책"), hdr("0.75"), hdr("0.9"), hdr("1.0")], row("P1 현행", ["32.3", "56.6", "90.5"]), row("P3", ["29.7", "56.5", "93.5"]),
    row("P2L", ["26.9", "44.8", "72.0"]), row("P4L", ["23.1", "44.3", "67.0"]), row("P2", ["22.5", "32.7", "43.1"]), row("P4 제안", ["19.4", "29.6", "40.6"], true)],
  { x: 8.92, y: t2 + 0.02, w: 3.64, colW: [1.12, 0.84, 0.84, 0.84], rowH: 0.3, margin: [0.02, 0.08, 0.02, 0.08], valign: "middle" });
  tile(s, 8.77, 4.98, 3.94, 0.88, "31.6% → 12.4%", "60분 넘게 머문 트럭 비율 (부하 0.9)");
  tile(s, 8.77, 5.97, 3.94, 0.88, "150 → 94분", "상위 5% 트럭 체류 (부하 0.9)");
  s.addNotes(NOTES[5]);
}

// =====================================================================
// 8. 3-2 Sources of the truck gain
// =====================================================================
{
  const s = page(8, "3-2", "실험 결과", "개선의 원천",
    ["부하 0.9 기준 27분 중 ", { t: "롤링 11.8 + 분담 12.1분 ≈ 90%" }, "  ·  게이트 정보는 3.1분"]);
  const top = card(s, 0.62, 1.85, 7.75, 5.0, "P4 − P1을 세 효과로 분해", "띠 = 95% 신뢰구간");
  const ix = 0.84, iy = top - 0.04, iw = 7.3, ih = 4.25;
  img(s, "f2_decomp.png", ix, iy, iw, ih);
  const se = at(ix, iy, iw, ih, A.decomp_share_end), re = at(ix, iy, iw, ih, A.decomp_roll_end);
  redBox(s, se[0] - 0.28, se[1] - 0.42, 0.56, re[1] - se[1] + 0.68);
  redText(s, "부하 1.0에서는\n분담이 가장 큼", se[0] - 2.2, se[1] - 0.98, 1.85, 0.5, "right");

  const t2 = card(s, 8.57, 1.85, 4.14, 2.2, "부하별 분해 (분)", "합 = P4 − P1");
  const hh = (t, c) => ({ text: t, options: { fontFace: F.M, color: c === INFO ? NAVY : "FFFFFF", fill: { color: c }, align: "center", fontSize: 11.5 } });
  const rr = (l, v, hi) => [l, ...v].map((x, k) => ({ text: x, options: { fontFace: k === 0 || k === 4 ? F.B : F.R,
    color: k === 0 ? INK : (k === 2 ? SHARE : (k === 4 ? NAVY : BODY)), align: k ? "center" : "left", fontSize: 12, border: [LN, LN, LN, LN], fill: { color: hi ? "DCE7F5" : "FFFFFF" } } }));
  s.addTable([[hh("부하", NAVY), hh("롤링", ROLL), hh("분담", SHARE), hh("정보", INFO), hh("합계", NAVY)],
    rr("0.75", ["5.4", "4.4", "3.0", "12.9"]), rr("0.9", ["11.8", "12.1", "3.1", "27.0"], true), rr("1.0", ["18.5", "28.9", "2.6", "49.9"])],
  { x: 8.72, y: t2 + 0.02, w: 3.84, colW: [0.76, 0.77, 0.77, 0.77, 0.77], rowH: 0.34, margin: [0.02, 0.06, 0.02, 0.08], valign: "middle" });
  finding(s, 8.57, 4.2, 4.14, 1.25, 1, "분담의 몫  34 → 45 → 58%", "부하가 커질수록 육측 YC가 바빠지고,\n해측 YC가 받아 주는 가치가 커진다", SHARE);
  finding(s, 8.57, 5.6, 4.14, 1.25, 2, "게이트 정보는 약 3분", "같은 정보를 규칙(P3)에 주면 효과 없음\n계획 위에서도 부하 1.0에서는 유의하지 않음", INFO);
  s.addNotes(NOTES[6]);
}

// =====================================================================
// 9. 3-3 QC stop
// =====================================================================
{
  const s = page(9, "3-3", "실험 결과", "해측 QC 정지",
    ["해측 YC가 리로케이션을 도와도 ", { t: "QC 정지와 마감 초과는 오히려 줄었다" }, "  ·  해측 이득은 롤링 계획 몫"]);
  const top = card(s, 0.62, 1.85, 7.75, 5.0, "QC 정지 P4 − P1과 세 효과", "막대 = 95% 신뢰구간 · seed 30");
  img(s, "f6_qc.png", 0.84, top - 0.04, 7.3, 4.25);
  tile(s, 8.57, 1.85, 2.0, 1.15, "245 → 190", "QC 정지 분/48h\n(부하 0.9, 25/30 seed)");
  tile(s, 10.71, 1.85, 2.0, 1.15, "−9 / −9 / −15", "해측 마감 초과 건수\n(세 부하 모두 유의)");
  finding(s, 8.57, 3.12, 4.14, 1.22, 1, "QC 이득은 롤링 계획에서", "적하 리로케이션을 마감 전에 미리 처리,\n롤링 효과는 세 부하 모두 유의", ROLL);
  finding(s, 8.57, 4.45, 4.14, 1.22, 2, "분담은 QC 정지를 늘리지 않음", "P2 − P2L: −13 / −21 / −17분 (유의하지 않음)\n해측 YC가 도와도 해측 손해는 없었다", SHARE);
  rrect(s, 8.57, 5.8, 4.14, 1.05, TINT, null, 0.04);
  T(s, [{ text: "주의  ", options: { fontFace: F.B, color: NAVY } }, { text: "QC 허용치 · 양하 버퍼는 가정값 → 절대 분보다 정책 간 차이로 읽음. P4 − P1 전체는 부하 1.0만 Holm 유의 (0.75 · 0.9는 p 0.06 ~ 0.07)", options: {} }],
    { x: 8.72, y: 5.86, w: 3.85, h: 0.95, fontSize: 10.5, color: BODY, valign: "middle", lineSpacingMultiple: 1.1 });
  s.addNotes(NOTES[7]);
}

// =====================================================================
// 10. 3-4 Mean vs variable
// =====================================================================
{
  const s = page(10, "3-4", "실험 결과", "평균 모형과 변동 모형",
    ["트럭 쪽 결론은 평균 모형으로도 나오지만, ", { t: "해측 위험은 변동을 넣어야 보인다" }]);
  const top = card(s, 0.62, 1.85, 7.95, 5.0, "변동 모형 대비 차이", "P1 · P4, 부하 1.0, seed 30");
  const ix = 0.75, iy = top + 0.02, iw = 7.7, ih = 3.9;
  img(s, "f3_meanvar.png", ix, iy, iw, ih);
  const m0 = at(ix, iy, iw, ih, A.forest_mean_row[0]), m1 = at(ix, iy, iw, ih, A.forest_mean_row[1]);
  redBox(s, m0[0] - 0.04, m1[1] - 0.04, m1[0] - m0[0] + 0.08, m0[1] - m1[1] + 0.08);
  T(s, "막대 = 95% 신뢰구간 · 속이 찬 점 = 0과 유의하게 다름 · 선박 · 트럭 도착은 그대로 두고 나머지 흔들림만 끔",
    { x: 0.8, y: 6.5, w: 7.6, h: 0.28, fontSize: 10, color: MUTE });
  finding(s, 8.77, 1.85, 3.94, 1.6, 1, "트럭 체류: 평균 모형과 같다", "P1 −1.6 ± 5.4분, P4 −1.8 ± 2.9분\n제안 효과도 −49.9 대 −50.2분");
  finding(s, 8.77, 3.55, 3.94, 1.6, 2, "QC 정지: 평균 모형이 적게 본다", "P1 −50분, P4 −40분 (약 15~25%)\n해측 마감 초과도 적게 나옴", RED);
  finding(s, 8.77, 5.25, 3.94, 1.6, 3, "가장 큰 변동 요인은 AGV 도착", "AGV만 고정해도 P1 QC 정지 −51분(유의)\nAGV가 몰릴 때 생기는 줄이 주 원인");
  s.addNotes(NOTES[8]);
}

// =====================================================================
// 11. 3-5 Sensitivity and capacity
// =====================================================================
{
  const s = page(11, "3-5", "실험 결과", "민감도와 처리 용량",
    ["리로케이션이 많은 블록일수록 효과가 크고, 같은 크레인 두 대로 ", { t: "트럭을 약 21% 더" }, " 받는다"]);
  const t1 = card(s, 0.62, 1.85, 5.95, 3.85, "반출 리로케이션 양 민감도", "seed 10");
  img(s, "f4_sens.png", 0.72, t1 - 0.02, 5.75, 3.1);
  const t2 = card(s, 6.76, 1.85, 5.95, 3.85, "처리 용량 곡선", "seed 10");
  const ix = 6.86, iy = t2 - 0.02, iw = 5.75, ih = 3.1;
  img(s, "f5_capacity.png", ix, iy, iw, ih);
  const c1 = at(ix, iy, iw, ih, A.cap_p1), c4 = at(ix, iy, iw, ih, A.cap_p4);
  s.addShape(pres.shapes.LINE, { x: c1[0], y: c1[1] + 0.22, w: c4[0] - c1[0], h: 0, line: { color: RED, width: 2, beginArrowType: "triangle", endArrowType: "triangle" } });
  redText(s, "+21%", c1[0], c1[1] + 0.27, c4[0] - c1[0], 0.28, "center");
  const box = (x, head, body) => {
    rrect(s, x, 5.85, 5.95, 1.0, TINT, null, 0.04);
    T(s, [{ text: head, options: { fontFace: F.B, fontSize: 12.5, color: NAVY, breakLine: true } }, { text: body, options: { fontSize: 11, color: BODY } }],
      { x: x + 0.2, y: 5.9, w: 5.6, h: 0.9, valign: "middle", lineSpacingMultiple: 1.1 });
  };
  box(0.62, "분담 효과 −1.5 → −9.5 → −27.8분 (부하 0.9)", "리로케이션 ×0.5면 분담 효과가 사라지고(유의하지 않음), ×1.4면 약 3배.\n해측 물량 ×1.25에서도 유지, 계획이 해측 분담 비중을 스스로 8%p 줄임");
  box(6.76, "현재 P1 체류 45.8분 기준, P4는 부하 1.09까지 유지 (+18 ~ +26%)", "P2와 P4가 거의 겹침 → 처리 능력은 게이트 정보가 아니라 계획과 분담에서.\n정보 시스템보다 크레인 운영 방식이 먼저");
  s.addNotes(NOTES[9]);
}

// =====================================================================
// 12. 4-1 Conclusion
// =====================================================================
{
  const s = page(12, "4-1", "결론", "결론 및 한계",
    ["트럭이 언제 오는지 아는 것보다, ", { t: "리로케이션을 누가 언제 할지 같이 계획하는 게 크다" }]);
  const cards = [["무엇이 줄었나", [["−27분", "트럭 체류 (부하 0.9)"], ["−56분", "QC 정지 / 48h"]], "체류 30/30 seed · QC 정지 25/30 seed 감소"],
    ["어디서 왔나", [["≈ 90%", "트럭 이득 중 롤링 + 분담"], ["롤링", "QC 이득의 대부분"]], "게이트 정보는 약 3분 · 분담은 QC를 늘리지 않음"],
    ["무엇에 쓰나", [["+21%", "같은 서비스 수준의 트럭"], ["약 3배", "리로케이션 ×1.4일 때 분담 효과"]], "리로케이션이 많은 블록부터 적용"]];
  cards.forEach(([h, nums, foot], k) => {
    const x = 0.62 + k * 4.08, w = 3.93;
    rrect(s, x, 1.85, w, 2.55, "FFFFFF", BORDER, 0.05);
    circleNum(s, x + 0.16, 1.98, 0.34, k + 1);
    T(s, h, { x: x + 0.6, y: 1.95, w: w - 0.75, h: 0.38, fontFace: F.B, fontSize: 13.5, color: INK, valign: "middle" });
    s.addShape(pres.shapes.LINE, { x: x + 0.15, y: 2.42, w: w - 0.3, h: 0, line: { color: BORDER, width: 0.75 } });
    nums.forEach(([big, cap], j) => {
      const nw = (w - 0.3) / 2, nx = x + 0.15 + j * nw;
      T(s, big, { x: nx, y: 2.52, w: nw, h: 0.6, fontFace: F.XB, fontSize: 24, color: NAVY, align: "center", valign: "middle" });
      T(s, cap, { x: nx + 0.05, y: 3.12, w: nw - 0.1, h: 0.42, fontSize: 10.5, color: MUTE, align: "center" });
    });
    rrect(s, x + 0.15, 3.62, w - 0.3, 0.62, TINT, null, 0.04);
    T(s, foot, { x: x + 0.22, y: 3.62, w: w - 0.44, h: 0.62, fontFace: F.M, fontSize: 11, color: NAVY, align: "center", valign: "middle" });
  });
  const t = card(s, 0.62, 4.55, 7.3, 2.3, "한계");
  T(s, bullets(["가상 데이터(집계 분포 + 잡음): 실제 터미널 성능으로 읽지 않음", "블록 적재 상태는 추적하지 않음, 리로케이션 수는 분포에서 뽑음",
    "QC 허용치 · 양하 버퍼 등 가정값 → QC 정지는 정책 간 비교로만", "최적화 시간 제한으로 실행마다 해가 조금 다를 수 있음 · 민감도 · 용량은 seed 10"]),
  { x: 0.8, y: t + 0.04, w: 7.0, h: 1.55, fontSize: 11.5, color: BODY });
  rrect(s, 8.07, 4.55, 4.64, 2.3, DEEP, DEEP, 0.05);
  T(s, "적용 방향", { x: 8.3, y: 4.68, w: 4.2, h: 0.4, fontFace: F.B, fontSize: 14, color: "FFFFFF", valign: "middle" });
  T(s, bullets(["리로케이션이 많은 블록부터 분담 롤링 계획 적용", "정보 시스템보다 크레인 운영 방식 개선이 먼저", "실제 QC 허용치 · 버퍼 값으로 해측 효과 재확인"]),
    { x: 8.3, y: 5.2, w: 4.25, h: 1.5, fontSize: 12, color: "FFFFFF" });
  s.addNotes(NOTES[10]);
}

// =====================================================================
// 13. End
// =====================================================================
coverLike("감사합니다", "질문 받겠습니다", "5팀   김민수 · 배서현 · 배준호", true)
  .addNotes(NOTES[11].replace("→ 3쪽", "→ 4쪽 (1-2)"));

(async () => {
  await pres.writeFile({ fileName: OUTNAME });
  await applyTheme(OUTNAME, THEME);
  require("child_process").execSync(`python3 /home/claude/deck3/fixlang.py "${OUTNAME}" && python3 /home/claude/deck3/fixfont.py "${OUTNAME}"`);
  console.log("written", OUTNAME);
})();
