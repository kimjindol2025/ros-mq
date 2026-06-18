# ROS 4th DOMAIN (Message Queue) — VERDICT

> 감독관(D) · 2026-06-18 · 대상 ROS v1 · 도메인: Message Queue (진짜 독립 패러다임 = confirmation loop 차단)
> 워커: A builder(049a0a9) · B red team(6c983e4) · C auditor(24e938d). 독립, /tmp 실측.

---

## 판정: ✅ PASS — 그리고 **confirmation loop를 실제로 깸**

이번 라운드는 단순 재확인이 아니다. **G-2가 4번째 도메인에서 부분 반례를 받아 정밀화**됐다.

| LAW | MQ 판정 | 의미 |
|---|---|---|
| **G-1** (검증 범위 밖 불변식의 거짓) | `[REPRODUCED]` (B·C 독립 수렴) | LAW 버팀 — forged `.commit`={offset:99, ack:0} → `stats()`가 거짓을 진실로 보고, 무결성 하향검사 없음 |
| **G-2** (저장 파생상태는 seam에서 늙음) | **`[PARTIAL]` — 부분 반례** | **정밀화 (아래 참조)** |
| **G-3 약화판** (자기보고 불가 실패엔 건강판정 불가) | `[REPRODUCED]` (C) | `stats()`에 lag/dup/loss/split-brain 카운터 0 — 큐가 자기 유실·중복을 못 말함 |

---

## 핵심 — G-2 충돌을 재현으로 닫음 (ROS 규율 P-03)

**충돌:** B `[REPRODUCED]`(늙는다) vs C `[PARTIAL]`(대체로 죽임). 토론 아닌 재현으로 종결.

**해소:** 둘은 *같은 메커니즘*을 다르게 라벨했다 — `committed_offset`은 **forward-only ratchet**(`_advance_commit`가 `committed+1`부터 앞으로만 스캔, 하향 안 함, `committed ≤ 진짜 ack 접두` 미검증).
- **재계산이 닫는 방향(아래)**: 저장값이 진실보다 낮으면 로그 replay가 치유 → C의 200/200 oracle 일치 = **이 방향은 G-2 죽음**.
- **재계산이 못 닫는 방향(위)**: 저장값이 진실을 앞서면 맹신, 영구 거짓 → B·C 둘 다 재현 = **이 방향은 G-2 생존**.

→ **G-2 정밀화 (LAW 갱신):** "저장된 파생상태는 *재계산이 미치지 못하는 방향*에서 늙는다. 재계산(replay-from-source) 규율은 seam을 **한 방향으로만** 닫는다." committed_offset은 G-2의 **첫 부분 반례** — 재계산이 antidote가 될 수 있음을 보였으나, 단방향이라 완전 면역은 아니다.

> 이것이 confirmation loop 차단의 증거다. 이전 3도메인은 G-2를 *확인만* 했다. MQ는 **재계산 규율이라는 antidote와 그 한계(단방향)**를 처음으로 드러냈다 — G-2가 그냥 또 맞은 게 아니라, *언제 죽고 언제 사는지*의 경계가 생겼다.

---

## MQ 고유 신규 패턴 (B·C 독립 수렴)
- **MQ-P1 Cross-Process Split-Brain Lease**: `threading.Lock`은 프로세스 경계 못 넘고 `inflight`는 프로세스별 메모리 → 같은 offset이 **타임아웃 0으로 동시에 2+ 컨슈머**에 전달. at-least-once(시간축 중복)와 구별되는 *동시각* 중복. 단일writer/DB-락 도메인엔 없던 큐 고유.
- **MQ-P2 Forward-Only Ratchet Cursor**: 위 G-2 정밀화의 일반형 — 단방향 자가치유 커서는 아래는 복구, 위는 영구 거짓.
- **MQ-P3 중간 찢김 = 로그 구멍**: `except: continue`가 임의 줄 드롭 후 계속 적용 → 메시지 침묵 손실 + orphan ack가 손실분을 committed로 승격. (P-01/G-1 계열의 MQ 발현)

## 자기반증 (워커 정직성)
- B: "멀티프로세스 동시 ack가 로그 손상" → `[REFUTED]`(PIPE_BUF 미만 append 원자성, 손실 0).
- C: "committed_offset이 늙는다" 자기가설 → 200-trial oracle로 `[REFUTED]` → G-2를 PARTIAL로 *스스로* 강등. (감사자가 자기 결론을 증거로 뒤집음)

---

## ROS에 대한 결론
- **보안 우연 아님 재확인 + 강화**: 4번째 독립 도메인(흐름/시간 패러다임)서 G-1 재현, G-3 약화판 재현, **G-2는 부분 반례로 정밀화**.
- **confirmation loop 차단 성공**: 사용자 우려대로 "같은 세계관 재확인"에 그치지 않고, G-2의 antidote(재계산)와 그 한계(단방향)라는 *새 지식*을 생성.
- **일반화(General)는 여전히 OPEN**: 이 라운드도 동일 인스턴스/문화/언어. cross-instance 미수행.
- **제약 이론 진전**: G-2가 "저장+신선 동시 불가"에서 → "재계산은 seam을 단방향만 닫는다(forward-only ratchet은 위쪽 seam 잔존)"로 정밀화. 불가능성의 *구조*가 더 선명해짐.

## 다음
- G-2 LAW 본문에 "재계산 규율 = 단방향 seam 닫힘" 정밀화 반영(캐논).
- 잔여: cross-instance 일반화(다른 AI/언어), Round 3.5(P1), G-3 약화판 정식 refutation(P2).
