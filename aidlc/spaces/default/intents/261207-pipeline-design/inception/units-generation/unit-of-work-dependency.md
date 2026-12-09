# 작업 단위 의존 관계

`components`의 호출 관계와 `decisions`를 단위로 묶은 것이다. 순서 선택이 아니라 위상만 적는다.

```yaml
units:
  - name: u1-canon-search
    kind: library
    depends_on: []
  - name: u2-memory
    kind: library
    depends_on: [u1-canon-search]
  - name: u3-model-eval
    kind: library
    depends_on: [u1-canon-search, u2-memory]
  - name: u4-broadcast
    kind: service
    depends_on: [u1-canon-search, u2-memory]
  - name: u5-production
    kind: library
    depends_on: [u3-model-eval]
  - name: u6-report
    kind: library
    depends_on: [u3-model-eval, u4-broadcast]
```

## 그림

```mermaid
flowchart LR
  u1-canon-search --> u2-memory
  u2-memory --> u3-model-eval
  u2-memory --> u4-broadcast
  u3-model-eval --> u5-production
  u3-model-eval --> u6-report
  u4-broadcast --> u6-report
```

텍스트 대체: 화살표는 먼저 있어야 하는 단위에서 그것을 쓰는 단위로 간다. u1 → u2 → (u3, u4). u3 → u5. u3과 u4 → u6. u1에서 u3, u4로 가는 직접 의존은 yaml에만 적었다.

## 연결 지점

| 쓰는 단위 | 제공 단위 | 연결 |
|---|---|---|
| u2 | u1 | 임베딩, 공개 범위 규칙, DB 적재 |
| u3 | u1 | 사실 공급원 인자를 가진 `react`, 지식 한계 함수, 기록용 가짜 백엔드 |
| u3 | u2 | `guard.py`, claim 추출과 모순 기록, 토큰 사용량 |
| u4 | u1 | 검색, 기록용 가짜 백엔드 |
| u4 | u2 | 회상과 저장, `guard.py`, 토큰 사용량 |
| u5 | u3 | `canon_violations` |
| u6 | u3, u4 | 평가 결과, `broadcast_runs` |

## 동시에 할 수 있는 것

- u3과 u4. 둘 다 `guard.py`에 함수를 하나씩 더하므로 합칠 때 파일 충돌이 날 수 있다.
- u4와 u5.

u3의 시나리오 실행은 u1에서 사실 공급원 인자를 받게 된 `broadcast.react`를 쓰므로 u4를 기다리지 않는다.
