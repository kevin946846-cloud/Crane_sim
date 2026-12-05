"""v10 = v9 + layout fixes from the design review."""
import sys
from pathlib import Path
from PIL import Image
from pptx import Presentation
from pptx.util import Emu
sys.path.insert(0, str(Path(__file__).parent))
from deck_lib import set_text, IN  # noqa

src, figd, out = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
prs = Presentation(src)
S = list(prs.slides)


def sh(k, sid):
    for x in S[k - 1].shapes:
        if x.shape_id == sid:
            return x
    raise KeyError((k, sid))


def put(k, sid, *lines):
    set_text(sh(k, sid), list(lines))


# 1-1: safety-distance label in 3 short lines
put(2, 88, "같은 레일", "교차 불가", "3베이 이상")
# 2-1: drop the side tag that collides with the box title
el = sh(5, 38)._element
el.getparent().remove(el)
# 2-2: 분담 card to two lines like the others
put(6, 20, "· 해측 YC: 본선 전 여유가 있으면 다음 대기 트럭의 반출 리로케이션",
    "· 육측 YC: 대기 트럭이 없으면 앞 60분 안 적하 리로케이션")
# 3-2: explicit line breaks in card 2
put(8, 20, "현행 대비 '계획' −57분, '계획 + 분담' −78분", "(분담 대비 −71분, 유의)",
    "적하 리로케이션을 마감 전 빈 시간에 미리 배치")
# 3-2: wider seaside figure, same rhythm as 3-1 / 3-3 / 3-4
pic = sh(8, 11)
f = figd / "f_sea.png"
w, h = Image.open(f).size
S[7].part.related_part(pic._element.blipFill.blip.rEmbed)._blob = f.read_bytes()
pic.left, pic.top, pic.width = Emu(int(0.7 * IN)), Emu(int(1.95 * IN)), Emu(int(7.3 * IN))
pic.height = Emu(int(7.3 * IN * h / w))
sh(8, 12).top = Emu(int(pic.top + pic.height + 0.1 * IN))
# 4-1: shorter last limitation bullet
put(11, 25, "· 가상 데이터(집계 분포 + 잡음): 실제 터미널 성능으로 읽지 않음",
    "· 적재 상태 미추적, 리로케이션 수는 분포에서 뽑고 위치는 결정하지 않음",
    "· 해측 마감은 QC 허용치 · 양하 버퍼 가정값 → 정책 간 비교로만",
    "· 분담 규칙은 한 가지만 시험 · 규칙에 B to B를 더하면 해측 차이가 크게 줄었다 (예비)")
prs.save(out)
print("saved", out)
