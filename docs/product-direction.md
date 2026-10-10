# Product brief: fewer things, without losing what matters

Status: discovery draft, based on the discussion of 2026-10-10. This describes the intended product, not functionality already implemented or an approved engineering plan. The core direction and journey come from the discussion; proposed starting scope, validation steps and unresolved decisions are marked below.

## Core function: find excess and help the user try living without it

Loot should discover belongings that overlap in purpose, propose groups worth reviewing, and help the user reduce the number of things they own while preserving the capabilities and comfort they care about.

The user should not have to identify the redundant group first. The application finds opportunities; the user chooses which group to work through in a review session. Within that session, Loot ranks candidates, explains the consequences of removing each one, asks relevant questions, and helps the user run a reversible trial before deciding whether to part with an item.

The central question is:

> If I stop using this item, what will change in my life, and can the things I keep cover what matters to me?

The objective is the smallest practical set for this person, subject to their needs and preferences. It is not a universal minimum item count. Preserving comfort and functionality is the aspiration; the application must expose uncertainty and trade-offs rather than guarantee that nothing will be lost.

### Functional overlap, not duplicate detection

Two things may look different and still cover the same need: a backpack and a sports bag can both carry equipment to the gym. Two similar jackets may cover different temperatures and therefore be poor substitutes.

A proposed group is a hypothesis of excess, not proof. Several interchangeable items may be necessary because they are used simultaneously, shared, washed, kept in different locations or held as backups. Infrequent use alone does not make an item unnecessary.

Groups can overlap. A backpack may belong to groups for commuting, swimming and short trips. A decision within one group must account for the item's roles outside that group.

## The review journey

### 1. Discover groups worth reviewing

Loot examines the known catalog and available user context, then offers groups with a short explanation of their shared purposes and why they may contain excess.

Example:

> Bags for short trips — five items. Several appear to cover similar trips. Review whether a smaller set would still work for you.

The application must distinguish known facts from inferred purposes and acknowledge incomplete catalog coverage. It cannot assume an unrecorded item does not exist.

The user selects a group and starts a review session. The detection algorithm, when analysis runs and how groups themselves are ordered remain open.

### 2. Show a ranked list of candidates

Within the group, show an ordered list of items to consider setting aside. The intended ordering starts with candidates whose removal appears to cause the least meaningful loss, considering the benefit of reducing possessions.

Factors to consider include:

- Coverage of the item's actual purposes by things the user would keep.
- Unique capabilities and the conditions in which they matter.
- Quality and comfort of the proposed substitutes.
- The user's preferences, attachment and stated reasons to keep an item.
- Frequency of use, seasonality and changes in activities.
- Condition, simultaneous use and backup requirements.
- Space or other burden relieved by removing the item.

Multifunctionality can make an item worth keeping, but it is not the sole ranking factor. A multifunctional item may perform its jobs poorly, while a single-purpose item may be indispensable. Count capabilities useful to this person, not every theoretically possible use.

The ranking method and weights are not decided. Avoid presenting a precise score as objective truth before it is validated.

### 3. Explain each candidate's consequences

Selecting an item shows:

- Why it is a candidate.
- Which known items could replace it, for which purposes.
- Disadvantages of those substitutions and any uncovered purposes.
- The benefit of removing it.
- Missing information that could change the recommendation.

Example:

> Blue sports bag. The black backpack could replace it for gym visits, and the travel bag for trips. You would lose a separate compartment for wet clothes. It would free one shelf position. Do you use that compartment when swimming?

Explanations should be grounded in the person's belongings and answers. A proposed substitute that would require a purchase must be identified as such; it does not establish that the existing collection already covers the need.

### 4. Ask questions that can change the decision

Questions can concern the whole group or a selected candidate. Ask when an answer can resolve uncertainty or change the ranking, rather than requiring a comprehensive questionnaire first.

Examples:

- Do you need both of these at the same time?
- Is the backpack comfortable with your swimming equipment?
- Does this item serve a purpose outside the group we are reviewing?
- Is there another reason you want to keep it?

Answers update the relevant user or item knowledge and may change the candidate order. Previously answered questions should not recur unless the information is ambiguous, conflicting or plausibly outdated.

Feedback such as "the substitute is uncomfortable" belongs in this conversation. A separate rating step is not required. Measuring whether the product helps is a discovery activity, distinct from asking the user to rate every suggestion.

### 5. Choose a reversible trial

Offer a trial of living without the selected item before an irreversible decision. The user chooses a suitable period, such as a week, a month or another duration, and can see the proposed substitutes.

Once an item is set aside, reassess later candidates against the remaining available set. Never recommend removing A because B replaces it and then removing B because A replaces it. Account for items already in a trial in other sessions as well.

A trial records an intention not to use the item. It does not delete its catalog entry or prevent the user from changing their mind.

### 6. Keep active trials visible and conclude them

An initial presentation can be a separate set of cards on the main screen. Each card identifies the item, trial end date and intended substitute, with actions to record that the item was needed or to finish the trial.

"Trying without" is proposed wording; the underlying concept is the user's agreement to set the item aside. Needing it is evidence, not failure. Ask what happened when useful, then allow the user to resume using the item or continue the trial.

At the end, the user can keep the item, extend the trial or decide to part with it. Absence of usage records is not evidence of non-use. A short trial also cannot resolve a seasonal need that never occurred during it.

The exact disposal choices and whether Loot follows the item through donation, sale or another outcome are not decided. Do not equate a decision to part with an item with actual removal.

## Knowledge needed to support the journey

The application needs to learn enough about the person to assess substitutions without repeating the same questions. "Memory" describes this capability; it does not imply one universal table or one large conversation summary.

### Separate information by meaning

| Information | Proposed home | Example |
|-------------|---------------|---------|
| Activities, habits and preferences | Separate facts associated with the user's profile | Goes swimming twice a week |
| Additional information about an item | Individual notes attached to that item | Uses this bag for swimming because of its wet compartment |
| Relationships between items | Explicit links between identified items | Wears this jacket with this sweater |
| Review sessions and trials | Application records with status and dates | Trying without the bag until the selected date |

Item notes should appear as part of the item's information. Separate notes make it possible to correct or remove one statement without rewriting a large text field. Physical tables, field types and APIs are not specified by this brief.

One answer can update more than one place. "I swim twice a week and always take this bag" establishes a general activity and an item-specific use. Do not copy the whole profile into every item note. During a review, assemble the relevant profile facts, notes, relationships and decisions together.

### Meaning, provenance and change

For each retained fact or note, preserve its meaning, relevant person or items, source, date and whether it is still current. Explicit statements must remain distinguishable from model inferences. Owning goggles does not establish a current swimming habit.

Proposed interaction: save clear answers with a concise notice and an option to edit or forget them. Clarify ambiguous references before attaching information to the wrong item. The user should be able to inspect general knowledge in their profile and item knowledge in the item's card.

When the user says they no longer swim, update the habit and reconsider affected recommendations. Do not automatically conclude that every swimming-related item is unnecessary. A changed statement supersedes the old one for current decisions.

Forgetting information must also prevent it from resurfacing through derived summaries or retrieval indexes. Rules for retaining source conversations and prior versions need an explicit decision before implementation.

Trials and session progress must be stored explicitly, not reconstructed only from model memory. All knowledge remains scoped to its account. The new storage of habits, answers and relationships must be covered by the existing privacy gate before real personal data is used in the cloud.

### Start with relevant answers, not exhaustive tracking

Self-reported usage and contextual questions may be sufficient for the first version. Automatic usage recognition from an outfit or scene photo is an exploratory idea, not a prerequisite. It would need to distinguish a specific owned item from similar items, and being visible in a photo from actually being used.

Semantic retrieval may later help find relevant notes. Neither a vector index nor a memory framework decides whether a fact is true, current or appropriate to retain.

## Wider product direction

The broader ambition is to help people buy fewer new things, value and understand what they own, discover new combinations and uses, and part with possessions that no longer serve them.

The excess-review journey is the proposed core because it directly connects those ambitions to an actionable decision. Cataloging, recognition and usage information support it. The product need not require exhaustive cataloging or daily tracking before it can provide value.

Reuse suggestions should be practically suitable for the person's needs. Novelty alone is not enough to make a substitution helpful.

## Proposed first slice and discovery work

These are recommendations for the next step, not a scheduled implementation commitment.

Preserve the whole journey in the first slice: application-proposed groups, user selection, ranked candidates, consequences, targeted questions, trial cards and a concluding decision. Bound the supported domain instead of making the user discover the excess manually. Bags and backpacks are one possible starting domain, not an agreed restriction.

Before implementing the analysis, run several assisted reviews on a small known collection. A human and model can produce the proposed groups and explanations while recording where judgment or missing information was needed. For repository fixtures and shared demonstrations, use synthetic data; the current cloud privacy gate still applies.

Capture for each review:

- Whether the suggested group was meaningful to the person.
- Whether a candidate and its replacement were plausible, and why not if rejected.
- Which questions materially changed the decision.
- How much effort was needed to supply the catalog and answers.
- Whether the person chose a trial, needed the item again, or ultimately parted with it.
- Whether the outcome preserved the capabilities and comfort they cared about.

The main uncertainty is whether Loot can produce a useful, trustworthy reduction decision. Similarity retrieval accuracy alone does not answer it. "Every item has a role" is a valid outcome. An accepted trial is an early signal; a completed decision with preserved comfort is stronger evidence. Do not optimize solely for recommendations accepted or possessions removed.

### Behaviors to validate in a prototype

- The user can begin with application-proposed groups rather than constructing one.
- Every candidate exposes losses, substitutes and uncertainty, not just a recommendation to remove it.
- A broader function set does not automatically make an item untouchable.
- A previously saved answer influences a later review without being asked again unnecessarily.
- Correcting or forgetting an answer changes subsequent reasoning.
- Overlapping groups and concurrent trials do not create circular substitutions.
- Selecting a trial preserves the item and makes the experiment visible and reversible.
- Trial completion supports keeping the item as well as parting with it.

## Decisions still needed before implementation

1. Initial audience and domain: which real situations and kinds of belongings should the first slice support?
2. Catalog coverage: how does Loot assess whether it has enough information to propose useful groups?
3. Discovery: when does analysis run, how are purposes represented, and how are groups ranked and refreshed?
4. Candidate ranking: how are meaningful losses and benefits compared without false precision?
5. Knowledge capture: which answers are saved automatically, how are inferences confirmed, and how do corrections propagate?
6. Sessions: what is retained between visits, and what happens when the catalog changes during a review?
7. Trials: how are durations chosen, needed-again events handled and endings presented? Notifications are not decided.
8. Outcomes: how are intention to part with an item and actual removal represented?
9. Evaluation: what evidence would justify implementation, revision or stopping the approach? Numeric targets are not yet set.

The next artifact should be a bounded implementation proposal informed by these reviews, with concrete examples and acceptance criteria. This brief does not choose a clustering algorithm, database schema, autonomous write tools or a UI layout. The current assistant is read-only; adding persistent knowledge and trials will require explicit write behavior and authorization design.

## Related decisions and documents

- [Architecture](architecture.md) describes the implemented system; the journey above is future work.
- [Roadmap](roadmap.md) records the completed stages; this brief does not add another scheduled stage.
- [Backlog](backlog.md) retains release gates and deferred work. BYOK through OpenRouter remains deferred: the author's key continues to fund AI calls. Changing who pays is independent of validating the core journey.
- [Deployment](deployment.md) remains the operational runbook. Public-release preparation is separate from this product discovery work.
