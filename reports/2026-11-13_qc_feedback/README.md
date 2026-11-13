# 본실험 v2: QC 되먹임 (2026-11-13)

가상 모수로 만든 시뮬레이션 결과만 들어 있다(원본 데이터 없음). v1(`reports/2026-11-12_main/`)과 같은 실험을 두 가지를 바꿔 다시 돌렸다.

- **해측 시간창을 QC 허용치에서 유도:** 양하는 AGV 도착 + 플랫폼 버퍼(2리프트), 적하는 QC 필요 시각 − AGV 주행 − 내리기. v1은 고정 W = 10분이었다.
- **QC 되먹임:** 블록이 늦으면 그 QC가 멈추고 이후 리프트가 같은 만큼 밀린다. 지연은 선박 안에서만 퍼진다.

## 실험 구성

- 정책 P1~P4, P2L, P4L × 부하 0.75 / 0.9 / 1.0 × seed 1~10, 배경 작업 기한 60분 = 180회
- 민감도: P1~P4 × 기한 30·120분 = 240회
- 기간: 월요일 00:00 시작, 웜업 4시간 제외, 측정 48시간

## 파일

| 파일 | 내용 |
|---|---|
| `runs.csv` | 실행별 지표. 새 열: `qc_stop_*`(QC 정지 분, 적하·양하별), `vessel_delay_*`(선박 작업 종료 지연), `vessel_delayed_share` |
| `summary_main.csv` | 부하 × 정책 평균(기한 60분) |
| `paired_main.csv` | 같은 seed끼리 짝지은 차이와 t 기반 95% 신뢰구간 |
| `sensitivity_*.csv` | 배경 작업 기한별 결과 |

## 재현

```
python tools/run_experiment.py --policies P1 P2 P3 P4 P2L P4L --out results/v2_main
python tools/run_experiment.py --policies P1 P2 P3 P4 --bg-due 30 120 --out results/v2_main
python tools/analyze.py results/v2_main
```
