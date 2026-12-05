# 2 × 2 재설계: 규칙 / MILP 시퀀싱 × 분담 없음 / 있음 (2026-12-05)

v7 초안 발표의 숫자 근거. 가상 모수 시뮬레이션 결과만 있다.

- P1 · P2L · P2: `results/main30_late` (v4 코드 그대로), P1S(규칙 + 분담, 새로): `results/ladder`
- 평균 모형: P1 · P1S · P2, 부하 1.0, seed 30 (P2L 평균 모형은 7 seed에서 멈춰 쓰지 않음)
- 처리 용량: P1 · P2는 `results/capacity30`, P1S는 `results/ladder`. P2L은 부하 0.75 · 0.9 · 1.0만.
- 리로케이션 양 민감도: P2 · P2L은 `results/sens30`, P1 · P1S는 `results/ladder`

```
python tools/run_experiment.py --out results/ladder --policies P1S --loads 0.75 0.9 1.0 --seeds 1-30
python tools/run_experiment.py --out results/ladder --policies P1 P1S P2 --loads 1.0 --seeds 1-30 --mean-model
python tools/run_experiment.py --out results/ladder --policies P1S --loads 0.8 0.85 1.1 1.2 --seeds 1-30
python tools/run_experiment.py --out results/ladder --policies P1 P1S --loads 0.9 1.0 --seeds 1-30 --go-rh-scale 0.5
python tools/run_experiment.py --out results/ladder --policies P1 P1S --loads 0.9 1.0 --seeds 1-30 --go-rh-scale 1.4
python tools/analyze_ladder.py results/main30_late results/ladder results/capacity30 results/sens30 reports/2026-12-05_ladder
python deck/figs_v7.py results/main30_late results/ladder results/capacity30 results/sens30 deck/v7 reports/2026-12-05_ladder
```

## 요점 (부하 0.9)
- 트럭 체류: P1 56.7 · P1S 41.5 · P2L 44.9 · P2 32.8분. 분담 −15.1(규칙 위) / −12.1(MILP 위), MILP 시퀀싱 −11.8(분담 없음) / −8.7(분담 있음), 상호작용 +3.0 ± 5.2 (유의 X).
- 해측 정시성 위반: 분담 −7 / −21 (유의 X), MILP 시퀀싱 −57 / −71 (Holm 유의). 마감 초과도 시퀀싱만 유의하게 감소.
- 평균 모형(부하 1.0): 트럭 체류 차이 없음. 정시성 위반은 19~35% 적게 봄. 규칙 분담의 해측 효과가 −3(유의 X) → −50(유의)로, 시퀀싱의 해측 효과는 −98 → −52로 잘못 보임.
- 처리 용량(현행 0.9 체류 기준): P1S 1.00 · P2L 0.94 · P2 1.09.
- 리로케이션 양 ×0.5 / 기준 / ×1.4: 분담 효과 규칙 위 3.0 → 15.1 → 41.7분, MILP 위 2.4 → 12.1 → 32.3분.
