# FACTS — Message Queue 도메인 (ROS 4th domain)

> D 취합 · 2026-06-18 · A(049a0a9)/B(6c983e4)/C(24e938d). 태그: REPRODUCED/REFUTED/PARTIAL.

| ID | 사실 | 증거 | 태그 | 출처 |
|---|---|---|---|---|
| MQF-01 | forged `.commit`={offset:99, ack:0} → recovery가 committed=99 보고, 하향 무결성검사 없음 | B·C 재현 | `[REPRODUCED]` | B·C |
| MQF-02 | committed_offset = forward-only ratchet: 진실보다 아래면 replay 치유, 위면 영구 거짓 | B 치유비대칭 + C 200/200 oracle | `[REPRODUCED]` | B·C |
| MQF-03 | 정직(무변조) 경로 200/200 시행서 커서 == 로그-only oracle (이 경로선 안 늙음) | C oracle | `[REPRODUCED]` | C |
| MQF-04 | 멀티프로세스 동시 consume → 같은 offset이 타임아웃0으로 2프로세스 동시 리스 | B·C 재현(락 프로세스경계 못넘음) | `[REPRODUCED]` | B·C |
| MQF-05 | 로그 중간 줄 찢김 → 메시지 침묵 손실 + orphan ack가 손실분 committed 승격 | B 재현 | `[REPRODUCED]` | B |
| MQF-06 | 비-int committed_offset(null/"5"/[1]) → 복구 크래시(TypeError 미포착, DoS) | B 재현 | `[REPRODUCED]` | B |
| MQF-07 | valid-JSON이나 `kind` 키 없는 줄 → 복구 KeyError 크래시(truncation엔 안전, 일반손상엔 취약) | C 재현 | `[REPRODUCED]` | C |
| MQF-08 | `stats()`에 lag/backlog/dup/loss/split-brain 카운터 0 — 큐가 자기 유실·중복 못 보고 | C | `[REPRODUCED]` | C |
| MQF-09 | A 명시 주장(셀프테스트·3프로세스 recovery)은 참 — claimed≠observed 모순 0 | C 전수 | `[REPRODUCED]` | C |
| MQF-10 | 멀티프로세스 동시 ack는 로그 손상 안 함(PIPE_BUF 미만 O_APPEND 원자성) | B 자기반증 200×3 | `[REFUTED]`(결함아님) | B |

## LAW 판정 요약
- G-1 `[REPRODUCED]`(MQF-01): 검증 밖 불변식 거짓 → LAW 버팀
- G-2 `[PARTIAL]`(MQF-02·03): forward-only ratchet = 재계산이 seam을 **단방향만** 닫음. 첫 부분 반례
- G-3 약화판 `[REPRODUCED]`(MQF-08): 자기보고 불가 실패엔 건강판정 불가
