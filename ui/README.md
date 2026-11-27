# UI (시뮬레이터 결과 보기)

`index.html`을 브라우저로 열면 됩니다(서버 필요 없음). 같은 폴더의 `data/inputs.js`를 읽습니다.
파일 하나로 공유할 때는 `dist/crane_sim_ui.html`을 쓰세요(데이터가 안에 들어 있음).

| 탭 | 내용 | 데이터 |
|---|---|---|
| 0 · 입력 시나리오 | 실험 전 seed별 작업량(트럭, 해측 작업, 리로케이션, 시간대별 크레인 작업량)과 본실험 결과의 관계 | `data/inputs.js` (`tools/export_ui_inputs.py`) |
| 1 · 개요 및 실시간 좌우 비교 | seed 3 · 부하 1.0 한 시간 재생, 두 정책 좌우 비교 | HTML 안 `REPLAY` |
| 2 · 정책 비교: 시간–베이 | 같은 한 시간의 크레인 위치–시간 궤적, 트럭별 체류 | HTML 안 `REPLAY` |
| 3 · 실험 결과 (v4) | 본실험 540회 요약, 분해, 처리 능력, 평균 대 변동 모형 | HTML 안 상수 (보고서 값) |

입력 요약 다시 만들기 (저장소 루트에서):

```bash
python tools/export_ui_inputs.py                     # seed 1-30 × 부하 0.75 / 0.9 / 1.0, 약 15초
python tools/export_ui_inputs.py --seeds 1-50 --loads 0.9
```

`data/inputs.js`와 `dist/crane_sim_ui.html`이 함께 갱신됩니다. 본실험 결과(`results/v3_main`, `results/v4_main30`)가
있으면 seed마다 P1 · P4 체류와 QC 정지가 붙습니다. 모든 값은 가상 모수(`virtual_v1`)로 만든 가상 데이터입니다.
