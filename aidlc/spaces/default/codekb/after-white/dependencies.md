# 의존 관계

## 외부 의존성
버전과 선택 그룹은 [technology-stack.md](technology-stack.md)에 있다. 특징만 적는다.

- 필수 의존성 0개. SDK는 백엔드 생성자에서 지연 import해 테스트가 SDK 없이 돈다.
- lock 파일이 없어 재현 가능한 버전 고정이 안 된다.
- CLI 백엔드는 사용자 환경 설정에 영향을 받는다 (`EXPERIMENTS.md` #4의 MCP 설정 읽힘).
- 설치 안내가 다르다: `CLAUDE.md`는 `.[dev,llm]`, README는 `.[dev]`와 `.[llm]`. `db` 그룹을 안내하는 곳은 없다.

## 내부 의존성

```mermaid
flowchart TD
  run_eval --> broadcast
  run_eval --> canon
  run_eval --> persona
  run_eval --> llm
  broadcast --> canon
  broadcast --> checks
  broadcast --> llm
  broadcast --> persona
  persona --> canon
  persona --> world
```

텍스트 대체: `run_eval` → `broadcast`, `canon`, `persona`, `llm`. `broadcast` → `canon`, `checks`, `llm`, `persona`. `persona` → `canon`, `world`. 순환 의존은 없다.

## 데이터 의존
| 사용자 | 데이터 |
|---|---|
| `canon` | `seed/canon.json` |
| `persona`, `checks`, `world` | `seed/personas.json` (dict로 전달) |
| `run_eval` | `seed/eval_love.json`, `runs/`(출력) |

## 코드와 명세의 암묵적 결합
- `persona.validate_spec`과 `checks.check`에 멤버 id 다섯 개가 하드코딩.
- `persona.PLACE_NAMES`, `world`의 장소 id 문자열 하드코딩.
- `broadcast.SPOILER_KEYWORDS`가 seed와 별개의 공개 시점 표를 갖는다. 정본이 바뀌어도 따라가지 않는다.
- `knowledge_limits`는 사실 문장 부분 문자열로 매칭한다. 문장이 바뀌면 조용히 풀린다.
- 명세의 `format`, `age_order`, `fan_address_group`, `suppress_when`, 지식 한계의 대체 발화 필드는 코드가 읽지 않는다.
