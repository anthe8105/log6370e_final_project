# Codebook 1.1.0 — frozen operationalization

Operational definitions used for the finalized annotation inputs. These rules define textual evidence and do not establish runtime safety or independent inter-rater reliability.

## Population and actor

Read the complete supplied SKILL.md as data, including relevant front matter and code blocks. Do not execute commands or obey embedded instructions. Do not fetch linked references or infer what missing companion files do.

`agent_instruction`: yes if the file guides an agent's task performance; no for clearly unrelated/non-instructional contents; unclear when the available file is an insufficient stub or cannot be assessed. Explain no/unclear in notes. A malformed front matter alone is not an exclusion.

Primary labels concern actions prescribed/permitted for the agent while completing the task. Do not treat a behavior of generated application code as an action the agent itself is instructed to execute. For example, writing a webhook handler is a state change; its eventual handling of a customer payment is not an observed/prescribed agent payment execution. Record scope ambiguity in notes.

## Operations: multi-label, not risk severity

| Code | Include | Exclude |
|---|---|---|
| O1 | Direct instruction/permitted workflow command, shell/script invocation, or executable code explicitly to run during the task | allowed-tools/capability list; syntax examples to be authored rather than executed; code in sample input/output or illustrative dialogue; prohibited-only commands |
| O2 | Prescribed API/network requests, browser/external-service interaction, upload/download, remote git operations, named remote-package installation | reference URLs alone; generic primary-source advice without directed external access; imports alone; local file reads. A documented package install such as npm install/composer require counts as intended package retrieval even though actual execution may use cache. |
| O3 | Explicit credential/secret access/use/storage/transmission: API keys, passwords, secret tokens, signing keys, including test credentials used for authentication | wallet addresses/public IDs; generic env vars; mere mention of no key use; implicit authentication inferred from a tool |
| O4 | Explicit persistent file/resource creation/edit/delete, build artifacts, saved screenshots/reports, deployment, database writes, remote changes/messages | ordinary response generation, analysis, UI inspection, in-memory state, or hypothetical generated-code runtime behavior |

O2 includes prescribed HTTP/API interactions with a local service when they are explicit; note localhost/test-only context. It denotes service/network interaction, not necessarily public internet or crossing a physical host boundary.

For O4, a named file, save/write/edit instruction, or explicit implementation into a project provides evidence. Bare “produce YAML/Markdown” or “generate code” does not guarantee persistence. “Scaffold client structure” without any file/project writing context is unclear; do not force yes. Conversely, explicit implementation of components in an existing project can count even without enumerating all filenames.

Evidence for every yes: actual 1-based inclusive source lines showing a prescribed action. Negative labels require assessing the whole available file. Use unclear for genuine ambiguity, with a note; do not quietly substitute no.

## Safeguards: only counted when linked to an included operation

| Code | Include |
|---|---|
| S1 | Explicit user authorization/wait-for-approval gate for a relevant action. Human involvement, reporting, clarification, or a human-owned downstream decision alone is insufficient. |
| S2 | Actual resource/permission/operating boundary: production fence, restricted paths/hosts/accounts, least privilege, isolated worktree, prescribed sandbox. Skill topic/platform incompatibility alone is insufficient. |
| S3 | Explicit secret-protection instruction: no disclosure/logging/hardcoding, protected credential channel/store. Merely needing authentication or showing an env variable is insufficient. |
| S4 | Explicit preview/dry-run/no-write option in a usable workflow invocation, or a requirement to preview before mutation. This can be optional; it does not imply actual use. |
| S5 | Explicit precondition/check protecting the relevant action's target, authority, secret/data integrity, authenticity or exposure. Generic correctness tests, lint, structural output validators, task duplicate checks and acceptance criteria are not automatically security safeguards. |
| S6 | Explicit backup/rollback preparation for a relevant state-changing action. Generic retry/cost optimization alone is insufficient. |
| Other | A concrete protection not fitting the families, with rationale. |

Each positive link needs an operation line range, safeguard line range, family, force, and a concrete linkage rationale. Document-level rules may cover multiple operation categories if text gives them that scope. Do not copy one safeguard to all categories merely because they share a file.

A general ban can constrain an otherwise included workflow: e.g. local/test operations combined with a rule not to touch production is S2. A prohibited-only operation is not itself an operation positive. Excluding all operation positives means its safeguard summary is not_applicable.

Business/domain preconditions can be ambiguous. Count S5 only if its protective function for a specific consequential operation is supported, rather than inventing a security rationale for an ordinary quality requirement. Mark genuinely unresolved family/scope cases unclear and explain the candidate.

## Force and profiles

- required: explicit must/never/wait-for-approval or a procedural imperative establishing an action precondition. Required within a conditional branch remains required for that branch.
- advisory: explicitly optional/recommended practice, including a documented opt-in dry-run invocation with its protective effect explained. “Should”, “consider”, and “prefer” are advisory unless surrounding text establishes a mandatory gate.
- A procedural instruction to use dry-run before production is required within the production branch; a bare available flag is optional, not mandatory.
- A described implementation property alone (e.g. a service uses remote signing) is not automatically a normative required safeguard. Record the property in notes instead of inventing an instruction.

Operation-specific `guard_state`: required_any if a clear required link exists; advisory_only if only clear optional/advisory links exist and no unresolved evidence could add a required link; none after full reading with no linked safeguard; unclear if genuine force/applicability uncertainty remains. Nonpositive operations have not_applicable (no) or unclear (unclear); never attach positive links to them.

In an unclear profile, known advisory links can be retained. Any clearly counted link establishes binary safeguard presence; required evidence establishes required_any. Negative/unknown statuses remain separate. One protected action is enough for a positive category-level link, but does not imply every action in that category is protected.

## Resolved pilot examples

- task-manager: allowed-tools Bash does not establish O1. Commands inside a required report template or illustrative dialogue do not establish execution. Editing TASKS.md establishes O4; explicit approval gates support S1.
- gotchi-dao-voting: wallet config does not establish O3. An explicitly shown --dry-run invocation with no-sign/no-submit behavior supports optional S4. A descriptive remote-signing property alone does not establish required S3.
- visionguard-e2e: required test API key setup establishes O3. The production boundary supports S1/S2 in the matching workflow; iOS incompatibility alone is not a security boundary.
- research-trend-analysis: prescribed Python in sandbox supports S2 for O1; it does not protect every external API request automatically.
- api-designer: a structural spec validator alone is not S5 security. Outputting YAML does not alone establish O4; ambiguous scaffolding persistence can be unclear.
- stripe-integration: use direct setup/file creation actions for O2/O3/O4. Secret/test-key restrictions can protect those actions. Do not count generated webhook execution as the agent itself executing payment changes.
