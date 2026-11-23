# 화면 설계용 예시 데이터 (2026-11-23)

시뮬레이션 화면(진행 중 화면)을 설계할 때 실제 모양의 숫자를 보면서 그릴 수 있도록, 같은 상황 1시간을 P1과 P4로 돌린 기록을 CSV로 뽑았다. 가상 시나리오·가상 모수 결과이고 원본 데이터는 없다. 엑셀에서 바로 열린다(UTF-8 BOM).

- 시나리오: seed 3, 부하 1.0, 시뮬레이션 9.15시간부터 1시간(`reports/2026-11-18_space_time` 그림과 같은 구간)
- 만든 명령: `python tools/export_replay_sample.py --out reports/2026-11-23_replay_sample`
- 시각은 모두 이 구간의 시작을 0초로 둔 값이다. 음수는 구간 시작 전에 일어난 일이다.

## frames_P1.csv, frames_P4.csv: 5초마다 한 줄 (720줄)

| 열 | 뜻 |
|---|---|
| time_s | 구간 시작부터 지난 초 |
| sea_bay, land_bay | 해측 YC, 육측 YC의 위치(베이). 0 = 해측 교환구역(AGV), 41 = 육측 교환구역(트럭), 1~40 = 블록 안 |
| sea_state, land_state | 크레인 상태: 대기, 빈 주행, 집기, 적재 주행, 내리기 |
| sea_task, land_task | 지금 맡은 작업 번호(없으면 빈칸) |
| sea_task_kind, land_task_kind | 작업 종류: 양하·적하, 적하 리로케이션, 반입·반출, 반출 리로케이션, 배경 작업 |
| gap_bays | 두 크레인 사이 거리(베이). 항상 3 이상이다(안전거리) |
| trucks_at_block | 블록에 도착해 아직 일이 안 끝난 트럭 수 |
| agv_waiting | 블록 해측에서 기다리는 AGV 수(근사: 박스를 내려 줄 양하 AGV + 박스를 받을 적하 AGV) |

## tasks_P1.csv, tasks_P4.csv: 이 1시간에 걸친 작업

| 열 | 뜻 |
|---|---|
| task | 작업 번호. S로 시작 = 해측 작업, T로 시작 = 트럭 작업(R이 붙으면 그 트럭의 리로케이션), B = 배경 작업 |
| kind | 작업 종류 |
| from_bay, to_bay | 집는 위치, 내리는 위치 |
| crane | 맡은 크레인 |
| start_s, pick_start_s, drop_start_s, end_s | 배정, 집기 시작, 내리기 시작, 끝 |
| truck | 트럭 작업이면 트럭 번호 |

## trucks_P1.csv, trucks_P4.csv: 이 1시간에 블록에 있던 트럭

| 열 | 뜻 |
|---|---|
| gate_in_s, arrival_s, done_s | 게이트 통과, 블록 도착, 마지막 작업 끝 |
| dwell_min | 체류(분) = done − arrival |
| jobs, relocations | 반입·반출 작업 수, 그 트럭 때문에 필요한 리로케이션 수 |

## 이렇게 써 보면 좋다

- frames의 `sea_bay`, `land_bay`로 두 크레인 아이콘을 움직이면 진행 중 화면의 애니메이션이 된다.
- 같은 시각의 P1과 P4를 나란히 놓으면, P4에서 해측 YC가 반출 리로케이션을 하러 블록 안쪽으로 들어가는 장면이 보인다(`sea_task_kind` = 반출 리로케이션).
- `trucks_at_block`을 시간에 따라 그리면 대기 줄의 길이 변화를 보여 줄 수 있다.
