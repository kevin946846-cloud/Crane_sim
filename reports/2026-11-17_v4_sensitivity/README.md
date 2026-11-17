# v4 민감도 실험 (2026-11-17)

가상 모수로 만든 시뮬레이션 결과만 들어 있다(원본 데이터 없음). v3 모형에 옵션 세 개를 더했고, 옵션을 끄면 v3 결과가 그대로 재현된다(seed 3, P1·P4로 확인).

| 실험 | 조건 | 정책 | 부하 | 실행 |
|---|---|---|---|---|
| QC 양하 버퍼 | 1·3리프트 (기준 2), 적하 규칙은 그대로 | P1, P2, P4, P4L | 0.9, 1.0 | 160 |
| 해측 지연 벌점 ρ | 10·1000 (기준 100) | P4 | 0.9, 1.0 | 40 |
| 트럭 예약 리드타임 | 도착 15·30분 전에 앎, 예상 도착 오차 표준편차 = 0.2 × 리드타임 (기준: 게이트 4~8분 전) | P3, P4 | 0.75, 0.9, 1.0 | 120 |

비교 기준은 `reports/2026-11-17_ld_rehandle/`(v3 본실험)의 같은 정책·seed·부하 실행이다.

## 요약

- 세 가정 모두에서 P4가 P1보다 트럭 체류가 짧다(부하 0.9: −21 ~ −23분, 10/10 seed).
- QC 정지의 절대값은 양하 버퍼에 크게 좌우된다(P4, 부하 0.9: 버퍼 1 → 300분, 2 → 183분, 3 → 137분). 트럭 체류는 버퍼와 무관하다.
- ρ를 10·1000으로 바꿔도 트럭 체류는 유의하게 변하지 않는다.
- 예약 리드타임을 15·30분으로 늘리면 도착 전 리핸들은 3~5배 늘지만 트럭 체류는 줄지 않는다(±1분 이내, 유의하지 않음). 리핸들 횟수가 고정된 모형에서는 정보가 작업 시점만 옮기기 때문으로 해석한다.

## 파일

| 파일 | 내용 |
|---|---|
| `summary.csv` | 설정 × 정책 × 부하 평균 (setting = base는 v3 본실험) |
| `paired.csv` | 설정 − 기준(같은 정책), 그리고 설정 안에서 P4 − P1 / P2 / P4L / P3. 짝지은 평균과 95% 신뢰구간 |

## 재현

```
python tools/run_experiment.py --out results/v4_sens --policies P1 P2 P4 P4L --loads 0.9 1.0 --ds-buffer 1
python tools/run_experiment.py --out results/v4_sens --policies P1 P2 P4 P4L --loads 0.9 1.0 --ds-buffer 3
python tools/run_experiment.py --out results/v4_sens --policies P4 --loads 0.9 1.0 --rho 10
python tools/run_experiment.py --out results/v4_sens --policies P4 --loads 0.9 1.0 --rho 1000
python tools/run_experiment.py --out results/v4_sens --policies P3 P4 --info-lead 15
python tools/run_experiment.py --out results/v4_sens --policies P3 P4 --info-lead 30
python tools/analyze_v4.py results/v4_sens results/v3_main
```
