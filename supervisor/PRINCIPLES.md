# PRINCIPLES — Message Queue 도메인 캐논 + LAW 교차판정

> D 취합 · 2026-06-18. 4번째 독립 도메인. 핵심: confirmation loop 차단 = G-2 정밀화.

## MQ 도메인 캐논
- **MQ-P1 Cross-Process Split-Brain Lease**: 인메모리 락 + 프로세스별 inflight → 같은 메시지가 동시각 다중 컨슈머에 전달. at-least-once(시간축)와 구별. 큐 고유.
- **MQ-P2 Forward-Only Ratchet Cursor**: 단방향 자가치유 커서 — 아래(저장<진실)는 replay 복구, 위(저장>진실)는 영구 거짓. = G-2의 antidote(재계산)와 그 한계.
- **MQ-P3 Mid-Log Tear = Silent Hole**: 중간 손상 줄 드롭 후 계속 적용 → 침묵 손실 + orphan ack 승격.

## LAW 교차판정 (4도메인 누적)
| LAW | 보안 | 검색 | DB | **MQ** | 상태 |
|---|---|---|---|---|---|
| G-1 검증 밖 불변식 거짓 | ✓ | ✓ | ✓ | ✓ REPRODUCED | LAW(ROS)/Strong Candidate(general) |
| G-2 저장 파생상태 seam aging | ✓ | ✓ | ✓ | **△ PARTIAL** | **정밀화**: 재계산은 단방향만 닫음 |
| G-3(약화판) 자기보고 불가→건강판정 불가 | ✓ | ✓ | △ | ✓ REPRODUCED | 약화판은 4도메인서 버팀 |

## 핵심 — G-2 정밀화 (이번 라운드 최대 산출)
**기존:** "저장된 파생상태는 원천과의 seam에서 늙는다. (저장+신선 동시 불가)"
**MQ가 추가:** 재계산(replay-from-source) 규율을 쓰면 seam이 **재계산 방향으로는 닫힌다**. 그러나 forward-only ratchet처럼 재계산이 *단방향*이면 반대 방향 seam은 남는다.
**갱신된 LAW G-2:** "저장된 파생상태는 *재계산이 미치지 못하는 방향*에서 늙는다. 완전 면역 = 모든 방향 재계산 = 저장 포기(전제회피)."
→ confirmation loop가 깨진 자리: 이전 도메인은 G-2를 확인만, MQ는 *antidote와 그 경계*를 발견.

## G-3 약화의 검증
약화 전("무용")은 DB서 PARTIAL이었으나, 약화판("자기보고 불가 실패엔 신뢰가능한 건강판정 불가")은 MQ서 [REPRODUCED] — 약화가 명제를 살림(unsafe at edges 문제 제거).
