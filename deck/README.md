# 발표 자료 소스

최종 발표 PPT의 그림을 다시 그리는 스크립트와 발표자 노트. 슬라이드 자체는 제출한 PPT가 기준이다.

- `figs_final.py`: 3-1(seed별 P1 → P4), 3-2(효과 분해), 3-4(평균 모형 비교) 그림.
  `python deck/figs_final.py reports/2026-12-03_final/deck_data.json <출력 폴더>`
- `f6_late_repro.py`: 3-3(해측 정시성) 그림.
  `python deck/f6_late_repro.py reports/2026-12-03_final/paired.csv <출력 파일>`
- `fig_capacity_final.py`: 3-5 오른쪽(처리 용량 곡선, seed 30).
  `python deck/fig_capacity_final.py reports/2026-12-03_capacity30 <출력 파일>`
- 3-5 왼쪽(분담 효과의 리로케이션 양 민감도, seed 30): `python tools/analyze_sens30.py results/main30_late results/sens30 reports/2026-12-03_sens30 <출력 파일>`
- `notes_v1.json`: 최종 PPT의 발표자 노트(슬라이드 순서대로).

그림 스크립트는 모두 상대 경로만 쓴다. 한글 글꼴은 Noto Sans CJK가 있으면 그것을 쓴다(없으면 시스템 기본 글꼴로 그려지고 숫자는 같다).
초안 단계의 빌드 스크립트(pptxgenjs, 초안 그림)는 작업 환경 경로에 묶여 있어 제출본에서 뺐다. 기록은 git 이력에 있다.
