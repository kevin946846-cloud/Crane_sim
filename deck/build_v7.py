"""v7 draft deck: 2 x 2 (rule / MILP sequencing x no sharing / sharing). Built on the team deck's design.

python build_v7.py <team2.pptx> <report dir> <fig dir> <out.pptx>
"""
import copy
import sys
from pathlib import Path

import pandas as pd
from pptx import Presentation
from pptx.util import Emu, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR

sys.path.insert(0, str(Path(__file__).parent))
from deck_lib import IN, new_slide_after, copy_shapes, shape_by_el, set_text, textbox, rect, badge, table, card, set_notes  # noqa

src, rep, figd, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
prs = Presentation(src)
S = list(prs.slides)
TITLE, BG, TMPL, METHOD, CLOSE = S[0], S[2], S[4], S[5], S[14]
NAVY, INK, MUTE, RED, BLUE = "1F3A5F", "262626", "5D6672", "C0392B", "2A5FA8"
LABEL = "트윈 ARMG 리로케이션  ·  5팀"

# ------------------------------------------------------------------ numbers
summ = pd.read_csv(rep / "summary.csv")
eff = pd.read_csv(rep / "effects.csv")
inter = pd.read_csv(rep / "interaction.csv")
shares = pd.read_csv(rep / "sharing_shares.csv")
tails = pd.read_csv(rep / "tails.csv")
mm = pd.read_csv(rep / "mean_model.csv")
cap = pd.read_csv(rep / "capacity.csv")
sens = pd.read_csv(rep / "sensitivity.csv")


def m(pol, L, k="dwell_mean_min"):
    return float(summ[(summ.policy == pol) & (summ.load.round(2) == L)][k].iloc[0])


def e(name, L, k="dwell_mean_min"):
    r = eff[(eff.effect == name) & (eff.load.round(2) == L) & (eff.measure == k)].iloc[0]
    return r


def f1(x):
    return f"{x:.1f}"


def red(x):          # reduction as a positive number
    return f"{-x:.1f}"


# ------------------------------------------------------------------ slide helpers
HDR = [2, 3, 4, 5, 6, 7, 8, 9, 10]
pages = []


def content_slide(after, code, title, sub):
    s = new_slide_after(prs, after)
    els = copy_shapes(TMPL, s, HDR)
    set_text(shape_by_el(s, els[4]), [code])
    set_text(shape_by_el(s, els[6]), [title])
    set_text(shape_by_el(s, els[7]), [LABEL])
    set_text(shape_by_el(s, els[9]), [sub])
    pages.append(shape_by_el(s, els[10]))
    return s


def find(slide, sid):
    for sh in slide.shapes:
        if sh.shape_id == sid:
            return sh


def lines_box(s, l, t, w, h, items, size=11, color=INK, gap=None):
    tb = textbox(s, l, t, w, h, items, size=size, color=color)
    if gap:
        for p in tb.text_frame.paragraphs:
            p.space_after = Pt(gap)
    return tb


def numbered(s, l, t, w, h, k, title, body, fill=RED, tsize=12.5, bsize=10.5):
    rect(s, l, t, w, h, line="C5D0DF", fill="FFFFFF", width_pt=1)
    badge(s, l + 0.3, t + 0.3, 0.34, str(k), fill=fill, size=10)
    textbox(s, l + 0.6, t + 0.12, w - 0.75, 0.36, [title], size=tsize, color=NAVY, bold=True)
    textbox(s, l + 0.6, t + 0.5, w - 0.75, h - 0.55, body, size=bsize, color="3F4752")


def notes(s, text):
    set_notes(s, text, TMPL)


# ------------------------------------------------------------------ 1. title
set_text(find(TITLE, 5), ["트윈 ARMG 블록의", "리로케이션 분담과 시퀀싱"])
set_text(find(TITLE, 6), ["리로케이션을 누가 하고 무엇을 먼저 할지 바꾸면",
                          "해측 마감을 지키면서 트럭 체류는 얼마나 줄어드는가"])
notes(TITLE, "인사하고 주제를 한 문장으로 소개합니다. 블록 하나에 크레인 두 대가 있고, 꺼낼 박스 위에 다른 박스가 있으면 먼저 치워야 합니다(리로케이션). "
             "이 일을 누가 하느냐, 그리고 크레인이 무엇을 먼저 하느냐를 바꾸면 트럭 대기가 얼마나 달라지는지를 시뮬레이션으로 봤습니다. "
             "모든 수치는 원본이 아니라 분포에서 다시 만든 가상 데이터로 돌린 결과입니다. (20초)")

# ------------------------------------------------------------------ 2. 1-1 background (edit existing)
set_text(find(BG, 6), ["연구 배경  /  블록, 리로케이션, 현행 운영"])
set_text(find(BG, 7), [LABEL])
set_text(find(BG, 9), ["같은 레일 위 크레인 두 대  ·  지금은 리로케이션을 그 차례에 자기 쪽 크레인이 직접 한다"])
set_text(find(BG, 103), ["실을 · 꺼낼 박스 위 박스를 먼저 옮긴다", "적하는 해측 YC, 반출은 육측 YC가 그 차례에 직접"])
set_text(find(BG, 128), ["현행 운영 (동원 기록에서 본 패턴)",
                         "해측 YC는 본선 순서대로, 육측 YC는 트럭이 블록에 온 순서대로. 반출 리로케이션은 그 트럭 차례에 육측 YC가, 미리 하지도 서로 돕지도 않는다"])
pages.append(find(BG, 10))
notes(BG, "블록 그림입니다. 위가 바다 쪽, 아래가 트럭 쪽이고, 크레인 두 대가 같은 레일 위에 있어서 서로 지나칠 수 없고 3베이 이상 떨어져야 합니다. "
          "해측 일은 QC 계획으로 미리 알지만 늦으면 배가 멈춥니다. 트럭 일은 트럭이 와야 압니다. "
          "리로케이션은 실을 박스나 꺼낼 박스 위에 있는 박스를 먼저 치우는 일입니다. "
          "아래 칸이 지금 운영입니다. 크레인이 빌 때마다 규칙으로 다음 일 하나를 고르고, 반출 리로케이션은 그 트럭 차례에 육측 크레인이 직접 합니다. 동원 기록에서도 이 패턴이었습니다. (50초)")

# ------------------------------------------------------------------ 3. 1-2 question and two decisions
s = content_slide(2, "1-2", "연구 질문  /  바꿀 수 있는 두 가지 결정",
                  "결정은 둘: 리로케이션을 누가 하나(분담), 무엇을 먼저 하나(규칙 → MILP)  ·  2 × 2로 분리")
rect(s, 0.62, 1.9, 6.0, 1.35, line=None, fill=NAVY)
textbox(s, 0.85, 2.0, 5.6, 0.3, ["연구 질문"], size=11, color="C9D6E8", bold=True)
textbox(s, 0.85, 2.32, 5.6, 0.9, ["리로케이션을 두 크레인이 나눠 맡고, 규칙 대신 MILP로 앞 60분의 순서를 짜면, "
                                  "해측 마감을 지키면서 트럭 체류는 얼마나 줄어드는가? 두 결정은 각각 얼마씩 기여하는가?"],
        size=12, color="FFFFFF", bold=True)
numbered(s, 0.62, 3.4, 6.0, 1.3, "A", "누가: 리로케이션 분담",
         ["빈 크레인이 상대 쪽 리로케이션도 맡는다", "해측 YC → 반출 리로케이션,  육측 YC → 적하 리로케이션"], fill=BLUE)
numbered(s, 0.62, 4.85, 6.0, 1.45, "B", "무엇을 먼저: 규칙 → MILP 시퀀싱",
         ["규칙: 크레인이 빌 때 지금 대기열에서 우선순위로 하나", "MILP: 사건마다 앞 60분 작업의 배정 · 순서 · 시각을 함께 계산",
          "(둘 다 사건마다 다시 결정한다. 차이는 앞을 보느냐)"], fill=BLUE)
# 2x2 grid
gx, gy, cw, ch = 7.75, 2.45, 2.35, 1.35
textbox(s, gx, 1.92, 2 * cw + 0.1, 0.3, ["A  분담  →"], size=10.5, color=MUTE, bold=True, align=PP_ALIGN.CENTER)
for j, t in enumerate(("없음", "있음")):
    textbox(s, gx + j * (cw + 0.1), 2.17, cw, 0.25, [t], size=10.5, color=MUTE, align=PP_ALIGN.CENTER)
textbox(s, 6.85, gy + 0.05, 0.85, 0.3, ["B ↓"], size=10.5, color=MUTE, bold=True, align=PP_ALIGN.CENTER)
for i, t in enumerate(("규칙", "MILP")):
    textbox(s, 6.85, gy + i * (ch + 0.1) + 0.5, 0.85, 0.3, [t], size=11, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
cells = [("P1", "현행 규칙", "EEF1F5", NAVY), ("P1S", "규칙 + 분담", "DCE6F2", NAVY),
         ("P2L", "MILP 시퀀싱", "DCE6F2", NAVY), ("P2", "MILP + 분담  (제안)", NAVY, "FFFFFF")]
for k, (code, name, fill, fc) in enumerate(cells):
    i, j = divmod(k, 2)
    x, y = gx + j * (cw + 0.1), gy + i * (ch + 0.1)
    rect(s, x, y, cw, ch, line=None, fill=fill)
    textbox(s, x, y + 0.28, cw, 0.45, [code], size=18, color=fc, bold=True, align=PP_ALIGN.CENTER)
    textbox(s, x, y + 0.8, cw, 0.3, [name], size=10.5, color=fc, align=PP_ALIGN.CENTER)
rect(s, 6.85, 5.4, 5.85, 0.9, line="C5D0DF", fill="F6F8FB", width_pt=0.75)
textbox(s, 7.0, 5.47, 5.6, 0.8, [[("목표  ", True), ("트럭 평균 체류 (블록 도착 → 마지막 작업 끝)", False)],
                                 [("조건  ", True), ("해측 정시성 위반 시간 · 마감 초과 건수: 나빠지면 안 된다", False)],
                                 [("제외  ", True), ("게이트 사전정보: 운영 결정이 아닌 외부 정보", False)]],
        size=10, color="3F4752")
notes(s, "질문은 하나입니다. 리로케이션을 두 크레인이 나눠 맡고, 규칙 대신 MILP로 앞을 보고 순서를 짜면 해측을 지키면서 트럭 체류가 얼마나 줄어드는가, 그리고 두 결정이 각각 얼마나 기여하는가. "
         "결정 A는 누가 하느냐, 분담입니다. 결정 B는 무엇을 먼저 하느냐입니다. 지금 규칙도 사건마다 다시 고르니까, 차이는 지금 대기열만 보느냐 앞 60분을 함께 보느냐입니다. "
         "그래서 오른쪽처럼 2 × 2로 정책 네 개를 만들었습니다. 현행 P1, 규칙에 분담만 더한 P1S, 분담 없이 MILP만 쓴 P2L, 둘 다 한 P2입니다. "
         "목표는 트럭 체류이고, 해측은 나빠지면 안 되는 조건으로 봅니다. (60초)")

# ------------------------------------------------------------------ 4. 1-3 related work
s = content_slide(3, "1-3", "연구 배경  /  선행연구와 이 연구의 위치",
                  "분담 · 재계획 아이디어는 Park 외(2010)에 있다  ·  이 연구는 두 결정의 효과를 나눠 흔들림 속에서 잰다")
table(s, 0.62, 1.95, 7.6, [["연구", "다룬 결정", "리로케이션", "평가"],
                           ["Park 외 (2010) OR Spectrum", "트윈 RMG 배정 · 순서, 앞 15분 재계획 (휴리스틱)", "독립 작업, 두 크레인 분담", "시뮬레이션"],
                           ["Zey 외 (2022)", "해측 피크 때 작업 분담 (핸드셰이크 베이)", "다루지 않음", "정적 최적화"],
                           ["Shin & Kim (2026) EJOR", "다중 크레인 MILP, 간섭을 ETD로", "다루지 않음", "정적 최적화"],
                           ["Boysen 외 (2017)", "간섭이 있는 크레인 스케줄링 분류", "", "리뷰"]],
      colw=[1.85, 2.85, 1.65, 1.25], rowh=0.62, size=9.5)
textbox(s, 0.62, 5.15, 7.6, 0.9, ["모형 분류: 간섭이 있는 크레인 스케줄링 (Boysen 외 2017)",
                                  "수업 분류: 두 크레인이 계속 들어오는 작업을 나눠 맡는 동적 잡숍 + 블록 앞 트럭 대기열",
                                  "계획 모델: Shin & Kim (2026)의 MP-ETD에서 간섭 제약과 MILP 구조를 가져와 목적식 · 리로케이션 선행 · 롤링을 바꿈"],
        size=9.5, color=MUTE)
numbered(s, 8.45, 1.95, 4.25, 1.3, 1, "두 결정을 나눠 잰다", ["기존은 분담과 순서 결정을 한 방법 안에서", "함께 바꿔, 어느 쪽 효과인지 알 수 없다"])
numbered(s, 8.45, 3.38, 4.25, 1.3, 2, "흔들림이 있는 운영에서", ["작업시간 · AGV · 트럭 도착이 흔들리는", "48시간 운영을 30번 반복해 비교"])
numbered(s, 8.45, 4.81, 4.25, 1.3, 3, "해측 마감을 조건으로", ["트럭만이 아니라 해측 정시성이", "나빠지지 않는지 함께 본다"])
notes(s, "선행연구입니다. 리로케이션을 두 크레인이 나눠 맡고 재계획하는 아이디어 자체는 Park 외 2010에 이미 있습니다. 그래서 분담이 새롭다고 하지 않습니다. "
         "다른 점은 세 가지입니다. 분담과 순서 결정을 따로 켜서 각각의 효과를 잰 것, 작업시간과 도착이 흔들리는 운영에서 반복 30회로 잰 것, 해측 마감을 조건으로 같이 본 것입니다. "
         "계획 모델은 Shin & Kim 2026의 MP-ETD를 바탕으로 했습니다. (40초)")

# ------------------------------------------------------------------ 5. 2-1 simulation model and experiment (edit existing)
set_text(find(METHOD, 4), ["2-1"])
set_text(find(METHOD, 6), ["연구 방법  /  시뮬레이션 모델과 실험 설계"])
set_text(find(METHOD, 7), [LABEL])
set_text(find(METHOD, 9), ["1초 단위 시뮬레이터에서 정책만 바꿔 같은 시나리오로 짝지어 비교  ·  정책 4 × 부하 3 × seed 30 = 360회"])
set_text(find(METHOD, 27), ["P2L · P2만  MILP 재계획: 트럭 도착 · 작업 끝 + 늦어도 5분마다"])
set_text(find(METHOD, 33), ["MILP 시퀀싱 모델  MP-ETD+ (Shin & Kim 2026 바탕)"])
set_text(find(METHOD, 35), ["목적: 트럭 흐름시간 합 + 100 × 해측 마감 초과",
                            "간섭: 두 작업 사이 최소 시간 간격(ETD)을 두어 막음",
                            "앞 60분 · 최대 40작업, 진행 중 · 다음 작업은 고정",
                            "실행은 배정 · 순서만 따름 (시각까지 지키면 체류 +9.1 / +23.4분)"])
set_text(find(METHOD, 40), ["seed 30 × 정책 4 × 부하 3 (0.75 / 0.9 기준 / 1.0) = 360회",
                            "웜업 4시간 + 측정 48시간, 같은 seed끼리 짝지어 비교 · Holm 보정",
                            "반복 30회: 예비 10개로 필요 수(15~104) 계산 → 반폭 ≈ 효과의 1/4",
                            "손 계산 11항목 초 단위 일치, 리틀의 법칙 L = λW 1% 안",
                            "입력은 집계 분포 + 잡음으로 다시 만든 값 → 정책 간 비교로 해석"])
pages.append(find(METHOD, 10))
notes(METHOD, "seed 하나가 시나리오 하나입니다. 배와 트럭 도착, 리로케이션 개수, 작업시간 흔들림이 정해지고, 정책을 바꿔도 같은 seed면 같은 시나리오가 들어갑니다. "
              "시뮬레이터는 1초 단위로 진행합니다. 두 크레인이 3베이 안으로 붙는지 매 초 봐야 하기 때문입니다. "
              "MILP를 쓰는 두 정책은 트럭이 오거나 작업이 끝날 때마다, 늦어도 5분마다 앞 60분 계획을 다시 풉니다. 간섭은 두 작업 사이 최소 시간 간격 ETD로 넣었습니다. "
              "실험은 정책 4개, 부하 3개, seed 30개로 360회입니다. 반복 수는 예비 실험으로 정했고, 손 계산과 리틀의 법칙으로 검증했습니다. (60초)")

# ------------------------------------------------------------------ 6. 2-2 policies
s = content_slide(5, "2-2", "연구 방법  /  비교하는 네 정책",
                  "규칙 두 개와 MILP 두 개, 각각 분담 없음 · 있음  ·  P1S(규칙 + 분담)가 있어야 분담 효과와 MILP 효과를 나눌 수 있다")
pol = [("P1", "현행 규칙", ["해측 YC: 본선 순서대로, 마감에서 거꾸로 계산해 딱 맞춰 시작 (적하 리로케이션 포함)",
                          "육측 YC: 트럭 도착순, 반출 리로케이션은 그 트럭 차례에"]),
       ("P1S", "규칙 + 분담", ["P1에 더해, 해측 YC는 본선 전에 여유가 있으면 줄 선 다음 트럭의 반출 리로케이션",
                            "육측 YC는 트럭이 없으면 앞 60분 안 적하 리로케이션"]),
       ("P2L", "MILP 시퀀싱", ["사건마다 앞 60분 작업의 배정 · 순서 · 시각을 MILP로",
                             "리로케이션은 자기 쪽 크레인만 (분담 없음)"]),
       ("P2", "MILP + 분담 (제안)", ["P2L과 같고, 리로케이션을 어느 크레인이 할지도 MILP가 정함",
                                  "해측 마감 벌점이 커서 해측에 여유가 있을 때만 돕는다"])]
for k, (code, name, body) in enumerate(pol):
    i, j = divmod(k, 2)
    x, y = 0.62 + j * 6.1, 1.95 + i * 1.75
    rect(s, x, y, 5.95, 1.6, line="C5D0DF", fill="FFFFFF", width_pt=1)
    rect(s, x, y, 1.15, 1.6, line=None, fill=NAVY if code == "P2" else ("DCE6F2" if code != "P1" else "EEF1F5"))
    textbox(s, x, y + 0.45, 1.15, 0.4, [code], size=17, bold=True, color="FFFFFF" if code == "P2" else NAVY, align=PP_ALIGN.CENTER)
    textbox(s, x + 1.35, y + 0.12, 4.5, 0.35, [name], size=12.5, bold=True, color=NAVY)
    textbox(s, x + 1.35, y + 0.52, 4.45, 1.0, ["· " + b for b in body], size=10, color="3F4752")
table(s, 0.62, 5.55, 12.05, [["효과", "분담 (규칙 위)", "분담 (MILP 위)", "MILP 시퀀싱 (분담 없음 / 있음)", "상호작용"],
                             ["계산", "P1S − P1", "P2 − P2L", "P2L − P1  /  P2 − P1S", "두 분담 효과의 차이"]],
      colw=[1.3, 2.3, 2.3, 3.75, 2.4], rowh=0.36, size=10)
notes(s, "네 정책입니다. P1은 지금 운영을 옮긴 규칙입니다. P1S는 여기에 분담만 규칙으로 더했습니다. 해측 크레인은 본선 작업 전에 여유가 있으면 줄 서 있는 다음 트럭의 리로케이션을, 육측 크레인은 트럭이 없으면 곧 실을 박스의 리로케이션을 합니다. "
         "P2L은 분담 없이 MILP로 순서를 짜고, P2는 MILP가 분담까지 정합니다. "
         "이렇게 놓으면 분담 효과를 규칙 위와 MILP 위에서 각각 재고, MILP 효과도 분담 유무별로 잴 수 있습니다. 둘의 차이가 상호작용입니다. (50초)")

# ------------------------------------------------------------------ 7. 3-1 truck dwell
L = 0.9
sr, sm, q0, q1, tot = e("share_rule", L), e("share_milp", L), e("seq_noshare", L), e("seq_share", L), e("total", L)
it = inter[(inter.measure == "dwell_mean_min") & (inter.load.round(2) == L)].iloc[0]
s = content_slide(6, "3-1", "실험 결과  /  트럭 체류",
                  f"부하 0.9: 현행 {f1(m('P1', L))}분 → 분담만 {f1(m('P1S', L))}분 → MILP + 분담 {f1(m('P2', L))}분  ·  두 결정의 효과는 거의 더해진다")
s.shapes.add_picture(str(figd / "f_dwell_2x2.png"), Emu(int(0.7 * IN)), Emu(int(1.95 * IN)), width=Emu(int(7.3 * IN)))
textbox(s, 0.7, 5.6, 7.3, 0.6, ["점 = 30개 seed 평균, 막대 = 95% 신뢰구간  ·  두 선이 거의 평행 = 상호작용이 작다"], size=9, color=MUTE)
numbered(s, 8.3, 1.95, 4.4, 1.3, 1, f"분담: −{red(sr['mean'])} / −{red(sm['mean'])}분",
         [f"규칙 위 {sr['wins']}/30, MILP 위 {sm['wins']}/30 seed에서 감소", "규칙으로 분담해도 효과가 크다"], fill=BLUE)
numbered(s, 8.3, 3.38, 4.4, 1.3, 2, f"MILP 시퀀싱: −{red(q0['mean'])} / −{red(q1['mean'])}분",
         ["분담 없을 때 / 있을 때", "분담 위에 더해도 체류가 더 준다"], fill=BLUE)
numbered(s, 8.3, 4.81, 4.4, 1.3, 3, f"둘 다: −{red(tot['mean'])}분 ({tot['wins']}/30 seed)",
         [f"상호작용 {it['mean']:+.1f} ± {it['hw']:.1f}분 (유의하지 않음)",
          f"60분 넘게 머문 트럭 {tails[(tails.policy=='P1')&(tails.load.round(2)==L)].over60.iloc[0]*100:.1f}% → "
          f"{tails[(tails.policy=='P2')&(tails.load.round(2)==L)].over60.iloc[0]*100:.1f}%"], fill=RED)
notes(s, f"트럭 체류입니다. 왼쪽 그림의 회색 선이 규칙, 파란 선이 MILP이고, 왼쪽 점이 분담 없음, 오른쪽 점이 분담 있음입니다. "
         f"기준 부하 0.9에서 현행 {f1(m('P1', L))}분이 규칙에 분담만 더해도 {f1(m('P1S', L))}분으로 {red(sr['mean'])}분 줄었습니다. MILP 위에서 분담 효과도 {red(sm['mean'])}분으로 비슷합니다. "
         f"MILP 시퀀싱은 분담이 없을 때 {red(q0['mean'])}분, 분담 위에 더해도 {red(q1['mean'])}분을 더 줄였습니다. 둘 다 하면 {red(tot['mean'])}분, 30개 seed 모두에서 줄었습니다. "
         f"두 선이 거의 평행하다는 건 두 효과가 거의 더해진다는 뜻이고, 상호작용은 유의하지 않았습니다. 부하가 클수록 차이가 커집니다. (60초)")

# ------------------------------------------------------------------ 8. 3-2 seaside
a = e("share_rule", L, "sea_late_sum_min"); b_ = e("share_milp", L, "sea_late_sum_min")
c = e("seq_noshare", L, "sea_late_sum_min"); d = e("seq_share", L, "sea_late_sum_min"); t2 = e("total", L, "sea_late_sum_min")
nq = [e("seq_noshare", x, "sea_late_n")["mean"] for x in (0.75, 0.9, 1.0)]
s = content_slide(7, "3-2", "실험 결과  /  해측 조건",
                  f"분담은 해측을 늦추지 않았고, 해측은 MILP 시퀀싱이 지켰다  ·  부하 0.9 정시성 위반 {m('P1', L, 'sea_late_sum_min'):.0f} → {m('P2', L, 'sea_late_sum_min'):.0f}분/48h")
s.shapes.add_picture(str(figd / "f_sea.png"), Emu(int(0.7 * IN)), Emu(int(1.95 * IN)), height=Emu(int(3.75 * IN)))
textbox(s, 0.7, 5.8, 7.2, 0.5, ["같은 seed끼리 짝지은 차이 · 선 = 95% 신뢰구간 · 속이 찬 점 = Holm 보정 후 유의"], size=9, color=MUTE)
numbered(s, 8.3, 1.95, 4.4, 1.3, 1, "분담은 해측을 늦추지 않음",
         [f"규칙 위 {a['mean']:+.0f}분, MILP 위 {b_['mean']:+.0f}분 (부하 0.9)", "세 부하 모두 유의한 변화 없음"], fill=BLUE)
numbered(s, 8.3, 3.38, 4.4, 1.3, 2, f"해측 개선은 MILP 시퀀싱에서",
         [f"분담 없을 때 {c['mean']:+.0f}분, 있을 때 {d['mean']:+.0f}분 (유의)", "적하 리로케이션을 마감 전 빈틈에 미리"], fill=BLUE)
numbered(s, 8.3, 4.81, 4.4, 1.3, 3, f"마감 초과도 {min(abs(x) for x in nq):.0f} ~ {max(abs(x) for x in nq):.0f}건 감소",
         ["MILP 시퀀싱 효과, 세 부하 모두 유의", "분담만으로는 유의한 변화 없음"], fill=RED)
textbox(s, 0.7, 6.2, 12.0, 0.4, ["주의  마감은 QC 허용치 · 양하 버퍼(가정값)로 계산 → 절대 분보다 정책 간 차이로 읽는다"], size=9.5, color=RED)
notes(s, f"해측입니다. 해측 크레인이 트럭 쪽을 도우면 배 작업이 늦어지지 않을까가 가장 큰 걱정이었습니다. 그림은 현행 대비 정시성 위반이 얼마나 변했는지입니다. "
         f"규칙 + 분담은 0 근처로, 분담이 해측을 늦추지 않았습니다. 해측이 줄어든 건 MILP를 쓴 두 정책이고, 부하 0.9에서 분담 없이 {abs(c['mean']):.0f}분, 분담과 함께 {abs(t2['mean']):.0f}분 줄었습니다. "
         f"MILP가 적하 리로케이션을 마감 전 빈 시간에 미리 해 두기 때문입니다. 규칙은 마감에서 거꾸로 계산해 딱 맞춰 시작해서, 작업시간이 흔들리면 늦습니다. "
         f"마감 시각은 가정값으로 계산했으니 절대값보다 정책 간 차이로 봐 주십시오. (60초)")

# ------------------------------------------------------------------ 9. 3-3 mean vs variable model
def mmr(p, k):
    r = mm[(mm.policy == p) & (mm.measure == k)]
    return r.iloc[0] if len(r) else None


mme = pd.read_csv(rep / "mean_model_effects.csv")


def me(model, eff_, k):
    return mme[(mme.model == model) & (mme.effect == eff_) & (mme.measure == k)].iloc[0]


s = content_slide(8, "3-3", "실험 결과  /  평균 모형과 변동 모형",
                  "평균 모형은 트럭 쪽 결론은 맞히지만, 해측에서는 분담 · 시퀀싱의 효과를 잘못 읽게 만든다")
s.shapes.add_picture(str(figd / "f_mean.png"), Emu(int(0.7 * IN)), Emu(int(1.95 * IN)), width=Emu(int(7.4 * IN)))
textbox(s, 0.7, 5.25, 7.4, 0.8, ["부하 1.0, seed 30 · 평균 모형 − 변동 모형 · 선 = 95% 신뢰구간 · 속이 찬 점 = 0과 유의하게 다름",
                                 "선박 · 트럭 도착은 그대로 두고 작업시간 · AGV 도착 · 게이트 주행 흔들림을 모두 끔"], size=9, color=MUTE)
d1 = {p: mmr(p, "dwell_mean_min") for p in ("P1", "P1S", "P2")}
l1 = {p: mmr(p, "sea_late_sum_min") for p in ("P1", "P1S", "P2")}
numbered(s, 8.4, 1.95, 4.3, 1.3, 1, "트럭 체류: 평균 모형과 같다",
         ["  ".join(f"{p} {d1[p]['diff']:+.1f}" for p in d1) + "분 (유의 X)",
          f"제안 효과도 같다: {me('variable','total','dwell_mean_min')['mean']:.1f} 대 {me('mean','total','dwell_mean_min')['mean']:.1f}분"], fill=BLUE)
numbered(s, 8.4, 3.38, 4.3, 1.3, 2, "정시성 위반: 평균 모형이 적게 본다",
         ["  ".join(f"{p} {l1[p]['diff']/l1[p]['var_mean']*100:+.0f}%" for p in l1),
          "AGV가 몰릴 때 생기는 줄이 평균엔 없다"], fill=BLUE)
r_v, r_m = me("variable", "share_rule", "sea_late_sum_min"), me("mean", "share_rule", "sea_late_sum_min")
q_v, q_m = me("variable", "seq_share", "sea_late_sum_min"), me("mean", "seq_share", "sea_late_sum_min")
numbered(s, 8.4, 4.81, 4.3, 1.45, 3, "평균 모형이면 틀린 결론",
         [f"규칙 분담의 해측 효과: {r_v['mean']:+.0f}분(유의 X) → {r_m['mean']:+.0f}분(유의)",
          f"MILP 시퀀싱의 해측 효과: {q_v['mean']:+.0f} → {q_m['mean']:+.0f}분 (절반으로)"], fill=RED)
notes(s, "수업에서 요구한 평균 모형 대 변동 모형 비교입니다. 선박과 트럭 도착은 그대로 두고 작업시간, AGV 도착, 게이트 주행 흔들림을 모두 끈 것이 평균 모형입니다. "
         "트럭 체류는 세 정책 모두 평균 모형과 차이가 없었고, 제안 효과도 똑같았습니다. "
         "반면 해측 정시성 위반은 평균 모형이 20~35% 적게 봅니다. 이전 실험에서 하나씩 꺼 보면 AGV 도착 흔들림이 가장 컸고, AGV가 몰려 올 때 생기는 줄이 평균에는 나타나지 않습니다. "
         f"더 중요한 건 결론이 바뀐다는 점입니다. 평균 모형으로만 봤다면 규칙으로 분담만 해도 해측이 {abs(r_m['mean']):.0f}분 좋아진다고 결론 냈을 겁니다. 실제 흔들림을 넣으면 그 효과는 사라지고, 해측을 지키는 건 MILP 시퀀싱입니다. "
         "그래서 이 문제는 평균 모형이 아니라 흔들림을 넣은 시뮬레이션으로 평가해야 합니다. (70초)")

# ------------------------------------------------------------------ 10. 3-4 where to use
def sv(scale, eff_):
    r = sens[(sens.scale == scale) & (sens.load.round(2) == 0.9) & (sens.effect == eff_)]
    return -r["mean"].iloc[0] if len(r) else float("nan")


capd = cap.set_index("policy").load_at_target
s = content_slide(9, "3-4", "실험 결과  /  어디에, 얼마나 쓸모 있나",
                  f"리로케이션이 많은 블록일수록 분담 효과가 크고, 현행 서비스 수준에서 P2는 부하 {capd['P2']:.2f}까지 버틴다 (트럭 약 {(capd['P2']/0.9-1)*100:.0f}% 더)")
s.shapes.add_picture(str(figd / "f_use.png"), Emu(int(0.7 * IN)), Emu(int(1.95 * IN)), width=Emu(int(7.6 * IN)))
textbox(s, 0.7, 5.5, 7.6, 0.5, ["seed 30 · 왼쪽: 리로케이션이 있는 반출 비율만 바꿈 · 오른쪽: 트럭 물량만 바꿈, 빨간 선 = 현행 P1의 부하 0.9 체류"], size=9, color=MUTE)
numbered(s, 8.5, 1.95, 4.2, 1.45, 1, "리로케이션 많을수록 분담이 크다",
         [f"MILP 위: {sv('gorh0.5','share_milp'):.1f} → {sv('base','share_milp'):.1f} → {sv('gorh1.4','share_milp'):.1f}분",
          f"규칙 위: {sv('gorh0.5','share_rule'):.1f} → {sv('base','share_rule'):.1f} → {sv('gorh1.4','share_rule'):.1f}분"], fill=BLUE)
numbered(s, 8.5, 3.53, 4.2, 1.45, 2, "같은 크레인으로 트럭을 더",
         [f"현행 체류 기준 버티는 부하 (기준 0.9)",
          f"P1S {capd['P1S']:.2f} · P2L {capd['P2L']:.2f} · P2 {capd['P2']:.2f}",
          f"→ 트럭 +{(capd['P1S']/0.9-1)*100:.0f}% / +{(capd['P2L']/0.9-1)*100:.0f}% / +{(capd['P2']/0.9-1)*100:.0f}%"], fill=BLUE)
numbered(s, 8.5, 5.11, 4.2, 1.2, 3, "적용 순서", ["리로케이션 많은 블록부터 분담,", "해측이 빠듯하면 MILP 시퀀싱까지"], fill=RED)
notes(s, "가정을 바꿔 봤습니다. 왼쪽은 리로케이션이 붙은 반출 비율만 바꾼 것입니다. 리로케이션이 많을수록 분담 효과가 규칙 위에서도 MILP 위에서도 커집니다. "
         "오른쪽은 트럭 물량을 늘리면서 체류를 그린 처리 용량 곡선입니다. 현행 기준 부하의 체류를 서비스 수준으로 잡으면, 제안 정책은 같은 크레인 두 대로 트럭을 더 받습니다. "
         "그래서 적용은 리로케이션이 많은 블록에서 분담부터, 해측이 빠듯하면 MILP 시퀀싱까지가 순서입니다. (50초)")

# ------------------------------------------------------------------ 11. 4-1 conclusion
s = content_slide(10, "4-1", "결론",
                  "트럭 대기는 분담으로 크게 줄고, 해측 마감을 지키며 더 줄이는 데는 MILP 시퀀싱이 필요하다")
numbered(s, 0.62, 1.95, 3.95, 2.3, 1, "누가: 분담",
         [f"트럭 체류 −{red(sr['mean'])}분 (규칙 위, 부하 0.9)", "규칙으로 해도 효과가 크고", "해측을 늦추지 않는다"], fill=BLUE, bsize=12.5)
numbered(s, 4.69, 1.95, 3.95, 2.3, 2, "무엇을 먼저: MILP 시퀀싱",
         [f"트럭 −{red(q1['mean'])}분 더 (분담 위)", f"해측 정시성 위반 {d['mean']:+.0f}분/48h", "해측 이득은 여기서만 나온다"], fill=BLUE, bsize=12.5)
numbered(s, 8.76, 1.95, 3.95, 2.3, 3, "흔들림을 넣어야 보인다",
         ["평균 모형이면 규칙 분담이", f"해측을 {abs(r_m['mean']):.0f}분 줄인다고 잘못 본다", "→ 변동 시뮬레이션이 필요한 이유"], fill=RED, bsize=12.5)
rect(s, 0.62, 4.45, 7.35, 1.85, line="C5D0DF", fill="FFFFFF", width_pt=1)
textbox(s, 0.82, 4.55, 7.0, 0.35, ["한계"], size=12.5, color=NAVY, bold=True)
textbox(s, 0.82, 4.95, 7.0, 1.3, ["· 가상 데이터(집계 분포 + 잡음): 실제 터미널 성능으로 읽지 않음",
                                  "· 블록 적재 상태는 추적하지 않고 리로케이션 수는 분포에서 뽑음, 위치는 결정하지 않음",
                                  "· 해측 마감은 QC 허용치 · 양하 버퍼 가정값 → 정책 간 비교로만",
                                  "· 규칙 + 분담(P1S)은 한 가지 규칙만 시험, 더 나은 규칙이 있을 수 있음"], size=10, color="3F4752")
rect(s, 8.12, 4.45, 4.59, 1.85, line=None, fill=NAVY)
textbox(s, 8.32, 4.55, 4.2, 0.35, ["현장 적용 순서"], size=12.5, color="FFFFFF", bold=True)
textbox(s, 8.32, 4.95, 4.2, 1.3, ["1. 리로케이션이 많은 블록부터 분담 규칙",
                                  "2. 해측 여유가 빠듯하면 MILP 시퀀싱",
                                  "3. 실제 QC 허용치 · 버퍼로 해측 효과 재확인"], size=10.5, color="FFFFFF")
notes(s, "정리하겠습니다. 누가 하느냐, 분담은 트럭 대기를 크게 줄이고 규칙으로 해도 효과가 있으며 해측을 늦추지 않습니다. "
         "무엇을 먼저 하느냐, MILP 시퀀싱은 트럭을 더 줄이고, 해측 정시성을 지키는 건 여기서만 나옵니다. "
         "그리고 평균 모형으로만 봤다면 규칙 분담이 해측도 좋게 한다는 틀린 결론을 냈을 겁니다. 흔들림을 넣은 시뮬레이션이 필요했던 이유입니다. "
         "입력이 가상 데이터라 절대값보다 정책 간 차이와 방향으로 봐 주십시오. 규칙 + 분담은 규칙 하나만 시험했다는 점도 한계입니다. (50초)")

# ------------------------------------------------------------------ reorder: title, 1-1, new..., closing; drop the rest
lst = prs.slides._sldIdLst
ids = list(lst)
keep_order = []
want = [TITLE, BG] + [x for x in prs.slides if x not in (TITLE, BG, METHOD, CLOSE) and x not in S] + [CLOSE]
new_slides = [x for x in prs.slides if x not in S]
order = [TITLE, BG, new_slides[0], new_slides[1], METHOD, *new_slides[2:], CLOSE]
part_of = {sl.slide_id: sl for sl in prs.slides}
id_el = {int(el.get("id")): el for el in ids}
order_ids = [sl.slide_id for sl in order]
pg = {sid: k + 1 for k, sid in enumerate(order_ids)}
for el in ids:
    lst.remove(el)
for sid in order_ids:
    lst.append(id_el[sid])
for el in ids:                                   # drop unused slides (relationship stays harmless; remove it too)
    if el not in list(lst):
        rId = el.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        prs.part.drop_rel(rId)
n = len(order)
for sl in order[1:-1]:
    for sh in sl.shapes:
        if sh.has_text_frame and "/" in sh.text_frame.text and sh.text_frame.text.strip().split(" / ")[0].isdigit():
            set_text(sh, [f"{pg[sl.slide_id]} / {n}"])
set_text(find(CLOSE, 4), ["감사합니다"])
prs.save(out)
print("saved", out, n, "slides")
