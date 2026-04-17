# code-glass-sphere · `risktool`

> 코드 변경(PR) 단위로 **리스크**를 그래프 기반으로 분석하는 경량 로컬 도구.
> *A local-first, graph-powered code change risk analyzer with an optional LLM "council".*

[![status](https://img.shields.io/badge/status-pre--alpha-orange)]()
[![python](https://img.shields.io/badge/python-3.10%2B-blue)]()
[![license](https://img.shields.io/badge/license-MIT-lightgrey)]()

---

## Why

대부분의 PR 리뷰 도구는 "무엇이 바뀌었는가"에 집중한다.
`risktool`은 한 걸음 더 간다 — **"이 변경이 무엇을 건드릴 수 있는가"**.

- **Call graph + Git 공변경(co-change)** 로 영향권(blast radius)을 계산한다.
- 각 노드에 **blast / fan-out / 결함 이력 / 테스트 보호막** 을 합친 합성 리스크 점수를 매긴다.
- 선택적으로 **소수 정예 Council**(Dependency Analyst, Contract Guardian, Historian, Test Auditor, Security Sentinel, Performance Observer, Red Team)이
  서로 다른 서브컨텍스트만 받아 해석한다. **Swarm이 아닌 Council** — 수천 에이전트는 필요 없다.
- **완전 로컬**로 동작한다. 클라우드 API 의존성 0.

## Core principles

| 원칙 | 무엇을 의미하는가 |
| --- | --- |
| **Local-first** | 모든 구성요소(그래프 DB, 파서, 선택적 LLM)가 로컬에서 구동. |
| **Deterministic foundation** | 그래프는 파서로 결정론적으로 추출. LLM은 *애매한* 의미 판단에만 선택적으로 투입. |
| **Reproducibility** | 모델·시드·프롬프트 해시를 모든 LLM 호출에 기록. |
| **Modularity** | LLM 백엔드, GraphDB, 파서, 에이전트가 모두 스왑 가능. |
| **Auditability** | 규칙 기반 신서사이저가 기본. LLM 신서사이저는 opt-in. |

## Architecture

```
┌───────────┐   ┌───────────────┐   ┌────────────────┐   ┌──────────────┐
│ git diff  │ → │ layered graph │ → │ blast radius   │ → │ risk scoring │
│ (PR 단위) │   │  · call       │   │  (BFS / PR)    │   │  composite   │
└───────────┘   │  · co-change  │   └────────────────┘   └──────┬───────┘
                │  · dataflow*  │                              │
                └───────────────┘                              ▼
                                               ┌───────────────────────────┐
                                               │ Council (optional, 5~7)   │
                                               │  Dependency Analyst       │
                                               │  Contract Guardian        │
                                               │  Historian                │
                                               │  Test Auditor             │
                                               │  Security Sentinel*       │
                                               │  Performance Observer*    │
                                               │  Red Team*                │
                                               │   ─────────────────────   │
                                               │  Synthesizer (rule | llm) │
                                               └──────────────┬────────────┘
                                                              ▼
                                                      terminal / JSON
                                                      report + top-N
```

`*` = roadmap / opt-in.

### Why a Council, not a swarm?

MiroFish류 시뮬레이션이 **수천 에이전트**를 돌린 이유는 "창발 현상"을 보기 위함이다.
코드 리스크는 창발의 문제가 아니라 **구조적·의미론적** 문제다.
하지만 한 시점(예: 성능만)으로만 보면 다른 종류의 위험을 놓친다.
따라서 `risktool`은 **소수의 전문 관점(≤7)** 을 병렬로 돌리고,
신서사이저가 이견을 드러낸다. **에이전트 간 disagreement 자체가 리스크 신호**다.

## Tech stack

| 레이어 | 도구 | 비고 |
| --- | --- | --- |
| 파서 | `tree-sitter`, `tree-sitter-python` | Python-only MVP |
| Git 이력 | `pydriller` | co-change / defect density |
| 그래프 연산 | `networkx` | BFS, PageRank |
| Graph DB (옵션) | `kùzu` (embedded) | 대형 모노레포용 |
| LLM 서빙 (옵션) | Ollama + Qwen2.5-Coder 7B | top-N 노드에만 |
| 임베딩 (옵션) | BGE-small | 의미 유사도 |
| CLI | `click` + `rich` | 터미널 출력 |

## Install

```bash
git clone https://github.com/malko-potatos/code-glass-sphere.git
cd code-glass-sphere
pip install -e .
# optional extras
pip install -e '.[graphdb,llm,dev]'
```

## Quickstart

```bash
# PR 범위 분석 (base..head)
risktool analyze /path/to/repo --base main --head HEAD

# JSON 출력
risktool analyze . --base main --head HEAD --format json > report.json

# 다중 관점 Council 활성화
risktool analyze . --base main --head HEAD --council

# PageRank 전파
risktool analyze . --base main --head HEAD --propagation pagerank --top 15
```

### Configuration

레포 루트에 `.risktool.yaml`을 두면 기본값을 덮어쓸 수 있다.

```yaml
propagation: bfs           # bfs | pagerank
max_depth: 4
top_n: 10
history_window_days: 365
weights:
  blast_radius: 0.35
  fan_out: 0.15
  defect_density: 0.30
  test_shield: 0.20
council:
  enabled: false
  dependency_analyst: true
  contract_guardian: true
  historian: true
  test_auditor: true
  security_sentinel: false
  performance_observer: false
  red_team: false
  synthesizer: rule        # rule | llm
llm:
  model: qwen2.5-coder:7b
  endpoint: http://localhost:11434
  max_nodes: 10
  seed: 42
```

## Project layout

```
code-glass-sphere/
├── pyproject.toml
├── README.md
├── src/
│   └── risktool/
│       ├── cli.py                 # `risktool analyze ...`
│       ├── pipeline.py            # diff → graph → blast → score → council
│       ├── config.py              # dataclass config + .risktool.yaml loader
│       ├── diff/parser.py         # git-range → changed symbols (PyDriller)
│       ├── graph/
│       │   ├── builder.py         # layered MultiDiGraph orchestrator
│       │   ├── call_graph.py      # tree-sitter call graph
│       │   └── cochange.py        # PyDriller co-change
│       ├── analysis/
│       │   ├── blast_radius.py    # BFS / personalized PageRank
│       │   └── risk_scorer.py     # composite score
│       ├── council/
│       │   ├── agents.py          # 7 specialist perspectives (stubs)
│       │   ├── base.py            # Verdict + Agent protocol
│       │   └── synthesizer.py     # rule | llm reconciliation
│       ├── llm/
│       │   └── ollama_client.py   # local model client (opt-in)
│       └── report/renderer.py     # terminal (rich) + JSON
└── tests/
    └── test_smoke.py
```

## Status · MVP scope

본 레포는 **pre-alpha**다. 현재 제공되는 것:

- ✅ 패키지 스캐폴드 + 실행 가능한 CLI (`risktool analyze ...`)
- ✅ Blast radius (BFS / PageRank) 및 합성 스코어러 — 그래프가 주어지면 동작
- ✅ Council 프레임워크 + 규칙 기반 synthesizer
- ✅ Ollama 클라이언트 스켈레톤 (시드·프롬프트 해시 기록)
- 🚧 Call-graph 추출기 (tree-sitter) — 스텁
- 🚧 Co-change 추출기 (PyDriller) — 스텁
- 🚧 Diff → changed symbols 매핑 — 스텁

스텁은 `NotImplementedError` 혹은 빈 이터레이터를 돌려주며,
CLI는 이를 경고로 변환해 계속 동작한다. 그래프가 비어 있으면 점수표도 비어 있다.

## Roadmap

- [ ] **M1 — Python call graph** (tree-sitter): import 해석, 메서드 디스패치 휴리스틱
- [ ] **M2 — PyDriller 배선**: changed methods → qualname, co-change 엣지
- [ ] **M3 — Test shield 레이어**: 테스트→소스 호출 커버리지 매핑
- [ ] **M4 — Council LLM backend**: Qwen2.5-Coder 7B via Ollama, 상위 N개 노드만
- [ ] **M5 — Counterfactual**: "이 PR을 이렇게 쪼개면 블래스트가 줄어든다" 제안
- [ ] **M6 — 언어 확장**: TypeScript, Go, Java (tree-sitter 문법 교체로)
- [ ] **M7 — Dataflow 레이어**: 타입 기반 파라미터 전파
- [ ] **M8 — CI/CD 통합**: GitHub Action, `risktool --fail-over 0.75`

## Development

```bash
pip install -e '.[dev]'
pytest                 # smoke tests
ruff check src tests
mypy src
```

## License

MIT. 자세한 내용은 [LICENSE](LICENSE) (TBD).

---

*"그래프가 토대, 소수 전문가 에이전트가 해석 층. 둘을 합쳐야 날카로운 도구가 된다."*
