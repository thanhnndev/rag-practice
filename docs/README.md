# docs/ — Project Documentation

## Directory Structure

```
docs/
├── README.md                           ← This file: documentation index
├── overview/                           ← Project context (read first)
│   ├── problem.md                      ← Problem statement & user pain points
│   ├── solution.md                     ← Solution overview & value proposition
│   └── mvp.md                          ← MVP scope & success criteria
├── architecture/                       ← Technical design
│   ├── overview.md                     ← System architecture, Triple-Gated flow
│   ├── retrieval-pipeline.md           ← Retrieval details: 3-Gate, RRF, rerankers, FAQ
│   ├── ingestion-pipeline.md           ← Data ingestion: chunking, embedders, Qdrant
│   ├── database-schema.md              ← Database schema: PostgreSQL, Qdrant, Neo4j, Redis
│   └── production.md                   ← Production guide: singleton, fallback, cache, eval
├── guide/                              ← User & operator guides
│   └── usage.md                        ← API usage: auth, sessions, chat sync/SSE
├── reference/                          ← Technical reference
│   ├── api.md                          ← API endpoints: routers, methods, auth
│   └── ui.md                           ← UI/UX guidelines: design tokens, components
├── design/                             ← Frontend design research
│   ├── SCOPE.md                        ← Frontend scope definition
│   ├── RECOMMENDATION.md               ← Design recommendations
│   └── research/                       ← UX research artifacts
│       ├── 01-frontend-analysis.md     ← Existing frontend analysis
│       ├── 02-user-flows.md            ← User flow diagrams
│       └── 03-ux-assessment.md         ← UX quality assessment
└── archive/                            ← Deprecated / historical documents
    ├── README.md                       ← Archive index
    ├── langsmith-alerts.md             ← LangSmith alert configuration (deprecated)
    ├── prompt-fix-golden-tests.md      ← Prompt fix notes
    └── plans/                          ← Old planning documents
        ├── langsmith-observability.md  ← LangSmith observability plan
        ├── add-doc-number.md           ← Doc number extraction plan
        └── optimize-neo4j-extraction.md← Neo4j optimization plan
```

## Reading Order for Evaluators

| Step | Document | Purpose |
|------|----------|---------|
| 1 | `overview/problem.md` | Understand the problem being solved |
| 2 | `overview/solution.md` | See the proposed solution |
| 3 | `overview/mvp.md` | Understand MVP scope |
| 4 | `architecture/overview.md` | System architecture overview |
| 5 | `architecture/retrieval-pipeline.md` | Core retrieval mechanism |
| 6 | `guide/usage.md` | How to use the system |
| 7 | `reference/api.md` | API reference |
| 8 | `../reports/SUMMARY.md` | Evaluation results |

## Reading Order for Developers

| Step | Document | Purpose |
|------|----------|---------|
| 1 | `architecture/overview.md` | System architecture |
| 2 | `architecture/retrieval-pipeline.md` | Retrieval pipeline details |
| 3 | `architecture/ingestion-pipeline.md` | Data ingestion pipeline |
| 4 | `architecture/database-schema.md` | Database schema |
| 5 | `architecture/production.md` | Production configuration |
| 6 | `reference/api.md` | API reference |
| 7 | `guide/usage.md` | Usage examples |

## Document Types

| Type | Location | Audience |
|------|----------|----------|
| **Project context** | `overview/` | Everyone — start here |
| **Technical design** | `architecture/` | Engineers, architects |
| **User guides** | `guide/` | Users, operators |
| **Technical reference** | `reference/` | Engineers, integrators |
| **Design research** | `design/` | Frontend developers, UX |
| **Historical** | `archive/` | Reference only |

---

*Last updated: 17/05/2026*
