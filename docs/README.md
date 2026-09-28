# Documentation

| Path | Contents | Update when |
|------|----------|-------------|
| [roadmap.md](roadmap.md) | Stages, their status and dependencies, open decisions | A stage starts or finishes, or a decision is made |
| [architecture.md](architecture.md) | How the system works: components, request flows, the search and RAG pipeline, error scenarios, the eval and known limits | A change alters a component, a flow, the pipeline or how an error reaches the user |
| [plans/](plans/) | One implementation plan per stage | Before and during that stage |
| [adr/](adr/) | Architecture Decision Records | A decision with lasting consequences is made |
| [backlog.md](backlog.md) | Work not scheduled into any stage | Any time |
| [debt.md](debt.md) | Provisional decisions and known gaps, with what each one blocks | A decision is taken provisionally, a gap is accepted, or an entry is resolved |
| [course.md](course.md) | Course requirements, where the plan covers them, deliberate deviations | A sprint's requirements arrive or change |
| [demo.md](demo.md) | The demo script: from a fresh clone to the demonstration, with the expected outcome and the cost of each step | The setup or the user journey changes |
| [deployment.md](deployment.md) | The runbook of the cloud deployment: going live, Supabase, Render, the checks, the seed, operations, backups and taking it down | The deployment, its settings or a provider's steps change |
| [prd.md](prd.md) | Original product requirements (partly superseded; see the notes inside) | Rarely |

Agent instructions live in `AGENTS.md` files, starting with [the one at the repository root](../AGENTS.md) ([ADR-0010](adr/0010-agents-md-files.md)).

## Conventions

- **Plan status:** `Proposal` (direction agreed, details open), `Planned` (ready to implement), `In progress`, `Done`. A plan is detailed only once its stage is next. Later stages stay short on purpose.
- **Changing a plan:** edit the plan itself and keep the roadmap table in sync. When a plan and the code disagree, the code wins, and the plan must be corrected.
- **ADRs:** use Nygard format (Status, Context, Decision, Consequences) with sequential numbers. Never rewrite an accepted ADR. Supersede it with a new one and mark the old one `Superseded by ADR-NNNN`.
- **Backlog:** each entry says why it matters and where to start. When an entry moves into a stage plan, delete it from the backlog.
- **Secrets:** never put credentials in any document, including examples. Use placeholders such as `OPENROUTER_API_KEY=`.
