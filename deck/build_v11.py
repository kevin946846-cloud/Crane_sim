"""v11 = v10 + a dedicated slide for the two-layer planning model (new 2-2); policies become 2-3."""
import sys
from pathlib import Path
from pptx import Presentation
from pptx.enum.text import PP_ALIGN
from pptx.util import Pt

sys.path.insert(0, str(Path(__file__).parent))
from deck_lib import new_slide_after, copy_shapes, shape_by_el, set_text, textbox, rect, badge, table, set_notes  # noqa

src, out = sys.argv[1], sys.argv[2]
prs = Presentation(src)
S = list(prs.slides)
NAVY, BLUE, RED, BODY, MUTE = "1F3A5F", "2A5FA8", "C0392B", "3F4752", "5D6672"


def sh(slide, sid):
    for x in slide.shapes:
        if x.shape_id == sid:
            return x
    raise KeyError(sid)


SIM, POL = S[4], S[5]

# ---------------------------------------------------------------- new slide after 2-1
s = new_slide_after(prs, 4)
els = copy_shapes(POL, s, [2, 3, 4, 5, 6, 7, 8, 9, 10])
set_text(shape_by_el(s, els[4]), ["2-2"])
set_text(shape_by_el(s, els[6]), ["연구 방법  /  계획 모델: 1층 + 2층"])
set_text(shape_by_el(s, els[9]), ["1층이 배 작업의 순서와 마감을 정하고, 2층이 그 안에서 트럭과 리로케이션을 사건마다 다시 짠다"])

# left: two layers
L, W = 0.62, 5.7


def layer(top, h, tag, title, who, rows, fill):
    rect(s, L, top, W, h, line="C5D0DF", fill="FFFFFF", width_pt=1)
    rect(s, L, top, 1.25, h, line=None, fill=fill)
    textbox(s, L, top + h / 2 - 0.45, 1.25, 0.4, [tag], size=17, bold=True, color="FFFFFF" if fill == NAVY else NAVY,
            align=PP_ALIGN.CENTER)
    textbox(s, L, top + h / 2 + 0.0, 1.25, 0.35, [who], size=9, color="DCE6F2" if fill == NAVY else NAVY,
            align=PP_ALIGN.CENTER)
    textbox(s, L + 1.42, top + 0.1, W - 1.55, 0.35, [title], size=12.5, bold=True, color=NAVY)
    tb = textbox(s, L + 1.42, top + 0.48, W - 1.55, h - 0.55,
                 [[(k + "  ", True), (v, False)] for k, v in rows], size=10, color=BODY)
    for p in tb.text_frame.paragraphs:
        p.space_after = Pt(2)


layer(1.95, 1.85, "1층", "해측 기준 계획", "모든 정책 공통",
      [("언제", "시뮬레이션 시작 시, 4시간 묶음마다"),
       ("정함", "해측 본선(양하 · 적하)의 순서와 계획 시각"),
       ("마감", "QC 허용치에서 역산: 양하 = AGV 도착 + 버퍼, 적하 = QC 필요 시각 − AGV 주행 − 내리기"),
       ("풀이", "MP-ETD, SCIP 10초 한도")], "DCE6F2")
textbox(s, L, 3.83, W, 0.32, ["↓  본선 순서 고정 · 마감 시각 전달"], size=10, bold=True, color=BLUE, align=PP_ALIGN.CENTER)
layer(4.17, 2.13, "2층", "롤링 계획 (MP-ETD+)", "계획 정책만",
      [("언제", "트럭 블록 도착 · 작업 끝마다 + 늦어도 5분마다"),
       ("범위", "앞 60분 · 최대 40작업, 진행 중 작업과 크레인별 다음 작업은 고정"),
       ("목적", "트럭 흐름시간 합 + 100 × 해측 마감 초과,  간섭은 ETD 최소 간격"),
       ("풀이", "CP-SAT 10초 한도, 매 계획의 98.8 ~ 99.6% 최적 증명"),
       ("실행", "배정 · 순서만 따르고 시각은 다음 계획에서 다시 계산")], NAVY)

# right: what layer 2 decides
R, RW = 6.55, 6.15
rect(s, R, 1.95, RW, 0.95, line=None, fill=NAVY)
from pptx.enum.text import MSO_ANCHOR
textbox(s, R + 0.25, 1.95, RW - 0.5, 0.95,
        ["해측 본선은 QC 계획 순서 고정 (시각만 결정)", "트럭 작업과 리로케이션은 순서 · 시각 · 담당을 결정"],
        size=13, bold=True, color="FFFFFF", anchor=MSO_ANCHOR.MIDDLE)
table(s, R, 3.08, RW, [["2층이 정하는 것", "순서", "시각", "담당 크레인"],
                       ["해측 본선 (양하 · 적하)", "고정 (1층)", "결정 (마감은 벌점)", "해측 YC"],
                       ["트럭 작업 (반입 · 반출)", "결정 (트럭끼리 교환 가능)", "결정", "육측 YC"],
                       ["리로케이션 (반출 · 적하)", "결정 (위 박스부터)", "결정", "분담 있음: 둘 중 선택\n분담 없음: 자기 쪽"]],
      colw=[1.65, 1.95, 1.2, 1.35], rowh=0.5, size=9.5)
rect(s, R, 5.3, RW, 1.0, line="C5D0DF", fill="F6F8FB", width_pt=0.75)
textbox(s, R + 0.15, 5.36, RW - 0.3, 0.9,
        [[("선행 제약  ", True), ("위 박스 리로케이션 → 아래 박스 → 반출 · 적하.  늦으면 반출 · 적하가 늦어져 목적식에 반영", False)],
         [("규칙 정책  ", True), ("2층 없이 1층 순서를 따르고, 크레인이 빌 때 규칙으로 다음 작업 하나 (현행 · 분담)", False)]],
        size=9.5, color=BODY)
set_notes(s, "계획 모델은 두 층입니다. 1층은 모든 정책에 공통으로, 시작할 때 배 작업의 순서와 계획 시각을 4시간 묶음으로 정하고, QC 허용치에서 거꾸로 계산해 마감 시각을 줍니다. "
             "2층은 계획 정책에서만 돌아갑니다. 트럭이 오거나 작업이 끝날 때마다, 늦어도 5분마다 앞 60분을 다시 풉니다. "
             "여기서 중요한 구분이 오른쪽 위 문장입니다. 배 작업의 순서는 QC 계획을 따라야 해서 바꾸지 않고, 언제 할지만 정합니다. 트럭 작업은 앞 60분 안에서 순서를 바꿀 수 있고, "
             "리로케이션은 순서와 시각, 그리고 분담 정책이면 어느 크레인이 할지까지 정합니다. 리로케이션은 목적식에 직접 없지만, 늦으면 반출이나 적하가 늦어지니까 선행 제약으로 값이 매겨집니다. "
             "실행할 때는 배정과 순서만 따르고 시각은 다음 계획에서 다시 계산합니다. (60초)", POL)

# ---------------------------------------------------------------- 2-1: the model box now describes the simulator
set_text(sh(SIM, 33), ["시뮬레이터 구성"])
set_text(sh(SIM, 35), ["진행: 1초 단위 + 사건 점프, 두 크레인 간격 3베이 매 초 확인",
                       "흔들림: 집기 · 내리기 시간, AGV 도착, 게이트 → 블록 주행",
                       "되먹임: 블록이 늦으면 QC 정지, 그 뒤 작업도 밀림",
                       "계획 정책은 2층 계획으로, 규칙 정책은 규칙으로 다음 작업 선택 (→ 2-2)"])
set_text(sh(SIM, 27), ["계획 정책만  2층 재계획: 트럭 도착 · 작업 끝 + 늦어도 5분마다"])
_p0 = sh(SIM, 19).text_frame.paragraphs[0]
_p0.runs[0].text = "1층 해측 계획"
for _r in _p0.runs[1:]:
    _r._r.getparent().remove(_r._r)

# ---------------------------------------------------------------- renumber
set_text(sh(POL, 4), ["2-3"])
order = list(prs.slides)
n = len(order)
for k, sl in enumerate(order, 1):
    for x in sl.shapes:
        if x.has_text_frame:
            t = x.text_frame.text.strip()
            if t.endswith("/ 13") and t.split(" / ")[0].isdigit():
                set_text(x, [f"{k} / {n}"])
            elif "부록 13쪽" in t or "본문 12장" in t:
                for p in x.text_frame.paragraphs:
                    for r in p.runs:
                        r.text = r.text.replace("부록 13쪽", f"부록 {n}쪽").replace("본문 12장", f"본문 {n - 2}장")
prs.save(out)
print("saved", out, n)
