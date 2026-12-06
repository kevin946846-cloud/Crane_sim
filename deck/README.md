# 발표 그림 소스

최종 발표(2 × 2 설계) 결과 장의 그림 4개를 다시 그린다. 슬라이드 자체는 제출한 PPT가 기준이다.

```bash
python deck/figs_v7.py results/main30_late results/ladder results/capacity30 results/sens30 deck/v9 reports/2026-12-05_ladder
```

| 파일 | 슬라이드 |
|---|---|
| `v9/f_dwell_2x2.png` | 3-1 트럭 체류 (2 × 2, 부하별) |
| `v9/f_sea.png` | 3-2 해측 정시성 (현행 대비 변화) |
| `v9/f_use.png` | 3-3 리로케이션 양 민감도 · 처리 용량 |
| `v9/f_mean.png` | 3-4 평균 모형과 변동 모형 |

`results/`의 원 실행 결과는 저장소에 없다(용량). 같은 명령으로 다시 만들 수 있고, 그림에 쓰인 집계값은 `reports/2026-12-05_ladder/`에 있다.
PPT를 조립한 스크립트는 작업 환경 경로에 묶여 있어 넣지 않았다. 이전 설계의 그림 스크립트는 `archive/deck_v4/`.
