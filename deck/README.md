# 발표 자료 소스 (2026-12-01 보관)

최종 발표 PPT를 만들 때 쓴 스크립트. 실제 최신본은 PowerPoint에서 직접 고친 파일(`5팀_최종발표_초안.pptx`, 팀장 PC)이므로, 이후 수정은 그 파일의 XML을 직접 고치는 방식이 안전하다(여기서 다시 빌드하면 PowerPoint에서 한 수정이 사라짐).

- `figs_final.py`: **최종본** 3-1(seed별), 3-2(효과 분해), 3-4(평균 모형 비교) 그림. `reports/2026-12-03_final/`을 읽는다. 3-3은 `f6_late_repro.py`에 같은 폴더의 `paired.csv`를 넣는다.
- `figs.py`: (초안) 그림 전부(matplotlib). 3-5 그림의 "게이트 정보" 범례와 "1.09" 라벨은 12/2에 PPT 그림 파일에서 직접 고쳤다. `reports/` 결과를 읽는다. 경로가 당시 작업 환경 기준이라 실행 전 확인.
- `figs_late.py`: 3-3, 3-4 그림의 정시성 위반 시간 판(2026-12-01). `data/late_paired.json`, `data/late_var.json` 사용.
- `build.js`, `build_bk.js`(예비 1~3), `build_extra.js`(목차, 예비 4): pptxgenjs 빌드.
- `notes_v1.json`: 발표자 노트. 2026-12-02 최종 PPT의 노트로 바꿈(정시성 위반 판, "하루" → "시나리오").

주의: `build*.js`와 `figs.py` 안의 문구·숫자는 초안 당시 기준이다(해측 지표 "QC 정지" 등). 발표의 최종 문구와 숫자는 제출 PPT가 기준이고, 본실험 숫자는 모두 `reports/2026-12-03_final/`에 있다.
