# Documentation

| Path | Contents | Update when |
|------|----------|-------------|
| [roadmap.md](roadmap.md) | Stages, their status and dependencies, open decisions | A stage starts or finishes, or a decision is made |
| [architecture.md](architecture.md) | How the system works, with the diagrams: components and modules, the API, request flows, the search and RAG pipeline, the assistant, the cloud deployment, error scenarios, the evals and known limits | A change alters a component, a flow, the pipeline, the deployment or how an error reaches the user |
| [adr/](adr/) | Architecture Decision Records | A decision with lasting consequences is made |
| [backlog.md](backlog.md) | The open work: the gates of going live, the provisional decisions with what each one blocks, and the deferred features and operations | Work is deferred, a decision is taken provisionally, a gap is accepted, or an entry is done |
| [demo.md](demo.md) | The demo script: from a fresh clone to the demonstration, with the expected outcome and the cost of each step | The setup or the user journey changes |
| [deployment.md](deployment.md) | The runbook of the cloud deployment: going live, Supabase, Render, the checks, the seed, operations, backups and taking it down | The deployment, its settings or a provider's steps change |

Agent instructions live in `AGENTS.md` files, starting with [the one at the repository root](../AGENTS.md) ([ADR-0010](adr/0010-agents-md-files.md)).

## Conventions

- **ADRs:** use Nygard format (Status, Context, Decision, Consequences) with sequential numbers. Never rewrite an accepted ADR. Supersede it with a new one and mark the old one `Superseded by ADR-NNNN`.
- **Backlog:** a deferred entry says why it matters and where to start; a gate or a provisional decision says what it blocks and how to resolve it. When the work is done, record the outcome where it belongs and delete the entry.
- **Secrets:** never put credentials in any document, including examples. Use placeholders such as `OPENROUTER_API_KEY=`.
