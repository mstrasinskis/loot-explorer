# Documentation

| Path | Contents | Update when |
|------|----------|-------------|
| [install.md](install.md) | The install guide: from two files to a first catalog with Compose, HTTPS in front with Tailscale Serve or Caddy, the hosts in the cloud, and what leaves an instance | The image, `compose.yaml`, the first start or a host's way of running it changes |
| [settings.md](settings.md) | Every setting of an instance, with its default, its bounds, when a change applies and what the image sets itself | A setting is added, removed or changes its default or its bounds |
| [running.md](running.md) | Running an instance: upgrades, backups and restores, a forgotten password, a new instance key, the logs and the first errors | An upgrade, a command of whoever runs the instance, a log line or an error that it names changes |
| [screenshots/](screenshots/) | The README's pictures of the app, on a desktop and a phone: the real frontend over hand-written sample API responses, not a model's output | A screen in the pictures changes: `npm run screenshots` in `../frontend/` takes them again |
| [product-direction.md](product-direction.md) | Discovery brief: the decluttering journey that Stage 8 built, user and item knowledge, proposed validation and open questions; the search in the chat with marks took its place ([ADR-0036](adr/0036-decluttering-in-the-chat.md)) | Only its status line: the body describes the design that ADR-0036 replaced |
| [excess-review-proposal.md](excess-review-proposal.md) | Implementation proposal for decluttering: the data model, the package, the API, the work order and the acceptance criteria, as Stage 8 built them, with the decisions taken while building; the search in the chat with marks took its place ([ADR-0036](adr/0036-decluttering-in-the-chat.md)) | Only its status line: the body describes the design that ADR-0036 replaced |
| [roadmap.md](roadmap.md) | The stages and their status, the steps of Stage 9, the next steps and the open decisions | A stage starts or finishes, or a decision is made |
| [architecture.md](architecture.md) | How the system works, with the diagrams: components and modules, the API, request flows, the search and RAG pipeline, the agents, the assistant, the data directory, error scenarios and known limits | A change alters a component, a flow, the pipeline, the data or how an error reaches the user |
| [testing.md](testing.md) | The tests, the smoke checks and the evals: the layers, what covers each area, what nothing checks, how each runs, and the runs that are committed | A test file, a check or an eval is added or changed, an eval or the smoke checks run, or a run is committed |
| [security-review.md](security-review.md) | The security review of the whole app: the trust boundaries, the findings fixed and open, the properties verified, the assumptions not verified, and a demo of the protections | A guard or a trust boundary changes, or an open finding is fixed |
| [adr/](adr/) | Architecture Decision Records | A decision with lasting consequences is made |
| [backlog.md](backlog.md) | The open work: the gates of going live, the provisional decisions with what each one blocks, the boards that the design canvas lacks, and the deferred features and operations | Work is deferred, a decision is taken provisionally, a gap is accepted, or an entry is done |
| [style-guide.md](style-guide.md) | Heather and Mist, the app's style: the tokens of both themes with their measured contrasts, the type, the radii, the spacing, the icons and the components, and the renders of the screens in [style-guide/](style-guide/) | A rule of the style changes, or the canvas draws a new board |
| [demo.md](demo.md) | The demo script: from a fresh clone to the demonstration, with the expected outcome and the cost of each step | The setup or the user journey changes |

The root [README.md](../README.md) shows the app and its start, then gives a short account of the code: it links to these documents, which hold the details. [CHANGELOG.md](../CHANGELOG.md) says what each release changes, [CONTRIBUTING.md](../CONTRIBUTING.md) how to propose a change, and [SECURITY.md](../SECURITY.md) how to report a vulnerability. Agent instructions live in `AGENTS.md` files, starting with [the one at the repository root](../AGENTS.md) ([ADR-0004](adr/0004-agents-md.md)).

## Conventions

- **ADRs:** Nygard format (Status, Context, Decision, Consequences) with sequential numbers. An ADR states its decision as it stands today: when a point changes, edit it, put the date in the status line, and leave the history to git. A decision that another ADR replaces gets `Superseded by ADR-NNNN` in its status. One withdrawn without a replacement leaves the repository, its idea goes to the backlog if it still has one, and its number stays a gap.
- **Backlog:** a deferred entry says why it matters and where to start; a gate or a provisional decision says what it blocks and how to resolve it. When the work is done, record the outcome where it belongs and delete the entry.
- **Secrets:** never put credentials in any document, including examples. Use placeholders such as `OPENROUTER_API_KEY=`.
