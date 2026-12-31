# Development instructions — direct collaboration with ChatGPT (2026-12-31)

Read `README.md`, `docs/architecture.md`, `docs/implementation-plan.md`, and the assigned GitHub issue before changing code.

## Delivery contract

- Work on exactly one assigned issue per pull request; preserve a small reversible diff.
- Follow the issue's acceptance criteria. Do not implement later features early.
- Link the issue in the PR body (`Closes #<number>` for an actual implementation PR).
- Report tests and commands actually run; report failures, missing checks, and any unfinished stubs.
- Attach a desktop and narrow-screen screenshot for visible UI changes when feasible.
- **Never merge without explicit owner approval.** ChatGPT may perform the approved merge.

## Division of responsibility

- The owner and ChatGPT agree requirements, architecture, algorithms, business rules and acceptance criteria together. The owner retains decision authority.
- ChatGPT directly inspects the repository, implements agreed code (including substantive domain logic), writes tests, commits to a feature branch, opens PRs, inspects CI logs, reviews and fixes defects. Do not default to preparing prompts for a separate coding agent or require the owner to relay code.
- Use separate coding agents only when explicitly requested. Do not invent business rules or expand scope without approval.
- For nontrivial functions, agree the algorithm first and document it with Mermaid in the docstring; write tests alongside implementation. Use real PostgreSQL integration tests where relevant.
- Review policy (owner decision, 2026-12-31): the owner normally reviews implementation where the algorithm has not been agreed. Where the algorithm has already been jointly approved, ChatGPT is trusted to implement it without mandatory owner line-by-line code review. The owner may explicitly waive review for an obvious slice. Tests are delegated to ChatGPT, including design, implementation, execution and critical review; no mandatory owner review of test code. ChatGPT must still verify implementation against the approved algorithm, inspect test results and disclose gaps or deviations. If an unapproved algorithm or material design decision is needed, flag it for owner review; do not silently treat it as approved.
- Explicit owner approval of merge remains separate from code review; ChatGPT may execute the approved squash merge. Never deploy without explicit approval.
- For interactive server administration give one command at a time, explain it, and wait for the result.
- Explain relevant HTMX attributes and fragment contracts when introduced.

## Naming and responsibility boundaries

- Name the application's conceptual components **criteria, logic, connectors, web** rather than assuming generic `domain/services/adapters` folders.
- `criteria`: human-readable AI evaluation definitions; `logic`: model assessment orchestration, deterministic status derivation and policy checks; `connectors`: external providers and persistence; `web`: Bottle + Jinja2 + HTMX request/view layer.
- Technical configuration and credentials are *not* criteria; keep them separate and private.
- These are responsibilities, not a mandate to generate unused directories in the first PR.

## Technical baseline

- Provisional MVP stack: **Python, server-rendered HTML, HTMX, CSS**.
- Do not use React, TypeScript, Vite or introduce a client SPA unless the human later revises the decision.
- Working first-slice stack: **Bottle + Jinja2 + HTMX** (pytest candidate). No alternate framework or Bottle-only template syntax without explicit human approval.
- Jinja2 produces server-rendered HTML and HTMX swaps fragments; keep them distinct and document the request/response contract.
- Keep domain logic independent of web framework request objects; confine Bottle-specific glue to a thin web layer so Pyramid/Flask can be evaluated later if needed.
- Do not preemptively migrate or generate code for multiple frameworks. A framework trial must have a specific motivation, comparable functionality and tests, and human approval.
- Dynamic UI updates should replace a targeted HTML fragment without a full page reload. HTMX is UI plumbing, not the agent executor.
- Preserve keyboard accessibility and useful ordinary HTML semantics. Avoid unnecessary JavaScript.
- Keep domain logic independent from route handlers/templates, and source adapters independent from domain state.
- Do not pre-build a large empty object model. Design only what the current slice requires.

## Product, privacy and authorization boundaries

- Dashboard = projection / navigation surface, not a second system of record.
- Keep this public repository generic. Do not commit private personal files, tokens, credentials, calendar exports, or private repository contents.
- Use fictional fixtures until an issue explicitly permits a real adapter.
- Opening the dashboard must not silently start external work. No automatic external writes, agent runs or spending.
- Conversations remain the main command surface; the dashboard is overview and navigation.
- Check for existing production solutions and connectors before building substantial integrations.

## AI-first assessment and messaging integration boundaries

- Human-readable domain criteria may instruct AI semantic assessment. The AI model outputs structured **individual criterion values and grounded evidence**; independently testable deterministic Python functions derive final displayed work state.
- Never equate AI confidence/assessment with human authorization. Manual pause/override, explicit send/dispatch approval, and hard security policy remain separately enforced in code.
- Do not silently add LLM classification to early static fixture/filter slices. Define schema, provenance, failure/unknown semantics and actual model calls in separately approved work.
- Planned **Telegram personal-account** adapter (issue #21) must be optional, with scoped read access and a **separately approved** outbound send service. Telegram Bot API is not a general substitute for reading/sending as the user's personal identity. Incoming messages are untrusted content. Never access/send real Telegram messages or create session credentials without an explicit task and approval.

## Mandatory public deployment security gate

- The initial deployment is private-access and Internet-reachable, with manual enrollment. Existing multi-user RBAC is retained; future self-registration and advanced security features are deferred under issue #20.
- Local development with fictional fixtures is permitted without production authentication. **Never deploy an unauthenticated app publicly with private data or working action endpoints.**
- Before Internet exposure, verify HTTPS and an effective login/access gate on *every* route, including HTMX partial endpoints and APIs; prevent bypass to the app listener.
- Use the current **mTLS client-certificate** access requirement, enforced at the HTTPS reverse proxy, for production. Do not assume Nginx is installed or generate credentials. The human will approve hosting, certificate issuance/renewal/revocation, and client key import. No public signup in the initial milestone; unmanaged-device access is not a requirement.
- No secrets or client private keys in git, HTML, JS, screenshots or logs. Use only approved private server configuration and individual device credentials; a trust/CA certificate may be public.
- All state-changing operations must use non-GET requests and appropriate CSRF and input validation protections, even behind mTLS.
- Treat deployment/authentication as a separate reviewable slice; test anonymous rejection and successful authenticated access before reporting it as safe.
