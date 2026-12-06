"""v12 = the user's v11 + line breaks / table widths / chart labels."""
import copy, sys
from pathlib import Path
from PIL import Image
from pptx import Presentation
from pptx.util import Emu
src, fig, out = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
prs = Presentation(src); S = list(prs.slides)
def sh(k, sid):
    for x in S[k-1].shapes:
        if x.shape_id == sid: return x
    raise KeyError((k, sid))
def put_keep(k, sid, *lines):
    tf = sh(k, sid).text_frame; paras = list(tf.paragraphs)
    while len(paras) < len(lines):
        paras[-1]._p.addnext(copy.deepcopy(paras[-1]._p)); paras = list(tf.paragraphs)
    for p_, line in zip(paras, lines):
        p_.runs[0].text = line
        for r in p_.runs[1:]: r._r.getparent().remove(r._r)
    for p_ in paras[len(lines):]: p_._p.getparent().remove(p_._p)
def cell(tb, i, j, *lines):
    tf = tb.cell(i, j).text_frame; paras = list(tf.paragraphs)
    while len(paras) < len(lines):
        paras[-1]._p.addnext(copy.deepcopy(paras[-1]._p)); paras = list(tf.paragraphs)
    for p_, line in zip(paras, lines):
        if not p_.runs: p_.add_run()
        p_.runs[0].text = line
        for r in p_.runs[1:]: r._r.getparent().remove(r._r)
# 1-1
put_keep(2, 103, "실을(적하) · 꺼낼(반출) 박스 위의 박스를 먼저 옮긴다", "적하는 해측 YC, 반출은 육측 YC가 그 차례에 직접")
# 1-2 research question in three lines
put_keep(3, 13, "리로케이션을 두 크레인이 나눠 맡고, 규칙 대신 MILP로 앞 60분 순서를 짜면",
         "해측 마감을 지키면서 트럭 체류는 얼마나 줄어드는가?", "두 결정은 각각 얼마나 기여하는가?")
# 1-3 table: header + Boysen relocation cell
tb = sh(4, 11).table
cell(tb, 0, 3, "검증 방식")
for i, r in enumerate(tb.rows):
    if r.cells[0].text.startswith("Boysen"):
        ref = tb.cell(i, 1).text_frame.paragraphs[0]
        dst = tb.cell(i, 2).text_frame
        for p_ in list(dst.paragraphs): p_._p.getparent().remove(p_._p)
        newp = copy.deepcopy(ref._p); dst._txBody.append(newp)
        dst.paragraphs[0].runs[0].text = "다루지 않음"
        for r_ in dst.paragraphs[0].runs[1:]: r_._r.getparent().remove(r_._r)
# 2-2: precedence line split after the period (keep bold labels)
tf = sh(6, 28).text_frame
p0 = tf.paragraphs[0]
runs = p0.runs
full = "".join(r.text for r in runs[1:])
a, b = full.split(".", 1)
runs[1].text = a.strip()
for r in runs[2:]: r._r.getparent().remove(r._r)
newp = copy.deepcopy(p0._p); p0._p.addnext(newp)
p1 = tf.paragraphs[1]
p1.runs[0].text = "            "
p1.runs[1].text = b.strip()
t2 = sh(6, 26)
ws = [1.75, 1.75, 1.2, 1.45]
for j, w in enumerate(ws): t2.table.columns[j].width = Emu(int(w * 914400))
# 2-3 effect table: two lines in the sequencing cell
t3 = sh(7, 31).table

# 4-1 limitations: break after the colon / comma
put_keep(12, 25, "· 가상 데이터(집계 분포 + 잡음)", "   → 실제 터미널 성능으로 읽지 않음",
         "· 적재 상태 미추적, 리로케이션 위치는 결정하지 않음", "   → 리로케이션 수는 분포에서 뽑음",
         "· 해측 마감은 QC 허용치 · 양하 버퍼 가정값 → 정책 간 비교로만",
         "· 분담 규칙은 한 가지만 시험 · 규칙에 B to B를 더하면 해측 차이가 크게 줄었다 (예비)")
# 3-3 figure with cleaner labels
pic = [x for x in S[9].shapes if x.shape_type == 13][0]
S[9].part.related_part(pic._element.blipFill.blip.rEmbed)._blob = (fig / "f_use.png").read_bytes()
prs.save(out); print("saved")
