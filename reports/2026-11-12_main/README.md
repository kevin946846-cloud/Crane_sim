# 본실험 결과 (2026-11-12)

가상 모수로 만든 시뮬레이션 결과만 들어 있다(원본 데이터 없음).

- 정책 P1~P4 × 부하 0.75 / 0.9 / 1.0 × seed 1~10, 배경 작업 기한 60분(본실험)과 30·120분(민감도) = 360회
- 효과 나누기: P2L·P4L(리핸들을 육측 YC만) × 부하 3 × seed 10, 기한 60분 = 60회
- 기간: 월요일 00:00 시작, 웜업 4시간 제외, 측정 48시간
- `runs.csv` 실행별 지표, `summary_main.csv` 부하 × 정책 평균(기한 60분), `paired_main.csv` 같은 seed끼리 짝지은 차이와 t 기반 95% 신뢰구간,
  `sensitivity_*.csv` 기한별 결과, `window_mean.csv`·`monday_hourly.csv` 웜업 확인(일요일 00:00 시작과 비교, 부하 1.0)

재현: `python tools/run_experiment.py --bg-due 60 30 120 --out results/main` → `python tools/analyze.py results/main` → `python tools/warmup_check.py results/main`
