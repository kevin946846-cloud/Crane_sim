# 발표 자료 소스 (2026-12-01 보관)

최종 발표 PPT를 만들 때 쓴 스크립트. 실제 최신본은 PowerPoint에서 직접 고친 파일(`5팀_최종발표_초안.pptx`, 팀장 PC)이므로, 이후 수정은 그 파일의 XML을 직접 고치는 방식이 안전하다(여기서 다시 빌드하면 PowerPoint에서 한 수정이 사라짐).

- `figs.py`: 그림 전부(matplotlib). `reports/` 결과를 읽는다. 경로가 당시 작업 환경 기준이라 실행 전 확인.
- `figs_late.py`: 3-3, 3-4 그림의 정시성 위반 시간 판(2026-12-01). `data/late_paired.json`, `data/late_var.json` 사용.
- `build.js`, `build_bk.js`(예비 1~3), `build_extra.js`(목차, 예비 4): pptxgenjs 빌드.
- `notes_v1.json`: 발표자 노트 초안.
