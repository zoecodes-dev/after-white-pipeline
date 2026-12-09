# API 문서

## 외부 API
HTTP, RPC, GraphQL 엔드포인트는 없다. SSE 전송은 units bolt 5의 계획이다.

## CLI
`python scripts/run_eval.py`

| 옵션 | 설명 |
|---|---|
| `--backend` | `claude`(기본), `codex`, `gemini`, `agy`, `anthropic`, `openai`, `gemini-api` |
| `--model` | API 백엔드는 필수 |
| `--only` | 케이스 id 하나 |
| `--note` | 실행 메모 |
| `--dump-raw` | CLI 원문을 `runs/raw-*.txt`로 저장 (API 백엔드에서는 무시) |

출력은 `runs/<시각>.jsonl`. 첫 줄은 `{"run": {backend, model, note}}`, 이후 케이스당 `case, member, seq, reply, output, blocked, leaks, violations, first_message_ms, total_ms, pass`.

## 내부 Python API
| 시그니처 | 계약 |
|---|---|
| `Backend.stream(system, prompt) -> AsyncIterator[str]` | 텍스트 조각. 실패는 예외 |
| `react(backend, canon, spec, member_id, published_seq, fan_reply, context=None) -> ReactionResult` | `sent`, `blocked`, `violations`, `first_message_ms`, `total_ms` |
| `split_messages_stream(chunks)` | `/` 또는 줄바꿈에서 완성된 메시지를 낸다 |
| `spoiler_hits(message, canon, published_seq, member_id) -> list[str]` | 걸린 핵심어. `canon`, `member_id`는 현재 미사용 |
| `Canon.load(path)`, `visible_facts(audience, published_seq)`, `hidden_from_fans(published_seq)` | 로딩·검증·공개 필터 |
| `load_spec(path)`, `system_card(canon, spec, member_id, published_seq)`, `turn_reminder(spec, member_id)` | 프롬프트 조립 |
| `check(member_id, text, spec, context) -> list[Violation]` | context 키: `praised`, `fear_touched`, `fan_apologized`, `reacting` |
| `WorldState.initial/check_broadcast/check_claim/can_interject/can_hear/record/check_event_consistency` | 세계 상태. 반응 경로에 연결 안 됨 |

## 외부 통합 계약
| 백엔드 | 호출 | 시스템 카드 전달 | 스트림 |
|---|---|---|---|
| `ClaudeCLIBackend` | `claude -p`, 도구 끔 | `--system-prompt` | 토큰 조각 |
| `CodexCLIBackend` | `codex exec --json`, 임시 폴더 | 프롬프트 앞에 붙임 | 완성 후 한 번 |
| `GeminiCLIBackend` | `gemini -p` | 앞에 붙임 또는 `GEMINI_SYSTEM_MD` | 조각 (실출력 미검증) |
| `AgyCLIBackend` | `agy --print`, `--sandbox` | 앞에 붙임 | 토큰 조각 |
| `AnthropicAPIBackend` | Messages stream | `system` + `cache_control` | 토큰 |
| `OpenAIAPIBackend` | Responses, `store=False` | `instructions` | 토큰 |
| `GeminiAPIBackend` | `generate_content_stream` | `system_instruction` | 조각 |

CLI 백엔드 4종은 본인 테스트 전용이며 타인이 쓰는 배포 경로에 연결하지 않는다. CLI 타임아웃은 줄 단위 120~180초, API 백엔드는 SDK 기본값이다.

## 데이터 계약 (`schema.sql`)
코드에서 사용하는 테이블은 없다. "대응"은 같은 개념의 Python 구조나 seed를 뜻한다.

| 테이블 | 대응 | 간극 |
|---|---|---|
| `stages`, `episodes`, `publish_state`(뷰) | seed `stages`, `episodes` | 코드는 `published_seq` 인자를 받고 `published_at`은 seed에 없다 |
| `entities` | seed `entities` | 컬럼 일치 |
| `facts` | `canon.Fact` | `canon_version`, `superseded_by`, `source_ref`가 코드·seed에 없다. seed에 사실 식별자가 없다 |
| `decisions` | seed `decisions` | 로딩만 하고 사용처 없음 |
| `chunks` | 없음 | `vector(1024)`, HNSW. `lyrics`·`conti` 원천 데이터 없음. `layer`·멤버 지식 한계 컬럼 없음 |
| `fans`, `fan_memories` | 없음 | |
| `persona_specs` | seed `personas.json` | 적재 코드 없음 |
| `world_clock`, `member_state`, `member_events` | `WorldState`, `MemberState`, `MemberEvent` | 영속화 없음, `event_id` 타입이 다르다(문자열 vs BIGSERIAL) |
| `broadcasts`, `fan_replies`, `clue_drops` | `SentMessage`(일부) | 저장 없음, `risky` 판정 코드 없음 |
| `eval_runs`, `eval_results` | `runs/*.jsonl` | JSONL만 쓴다 |

`schema.sql`은 `IF NOT EXISTS`나 마이그레이션 도구 없이 한 번 적용하는 형태다.
