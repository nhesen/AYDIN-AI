DigiCell recovery audit — branch feat/recover-9-points

Base: d62e3f2fb2e81fb2f336c06a90adfebe6e6dbc7c. Organizer result: **40.694/50**, not invalidated by local tests. Main and Railway were not changed.

Proven defects and fixes:

- A question about the previously recommended package returned before applying a new budget, duration, volume or reserve. Read-only product detail and recalculation now run together. An unaffordable4GB need is not silently downgraded to3GB.
- “Tarifimi dəyişmədən” triggered tariff-change guidance and TAR-02/TAR-03. Negative change language is excluded; a current-tariff question alongside an add-on no longer substitutes DigiMax3GB for the authenticated tariff.
- Multiple safe clauses were lost after privacy refusal, roaming troubleshooting, or eligibility questions. Bounded read-only completion now preserves own-account facts, separately requested prices, the95% restriction and unknown country pricing. It never enters payment routing.
- Follow-up renewal questions lost the chosen product; “Bunu sən icra etdin?” after cancellation guidance lost context. Both now use the preceding grounded context and explicitly distinguish guidance from execution.
- Recommendation wording inferred video/hotspot use from a request for the largest volume. The reason now states only the requested constraints.
- Recognized withdrawal could pause before its hold while another worker paid. A shared admission lease serializes observation and dispatch; lock order is chat→admission→hold, with no chat lease acquired by admission.
- Early approvals in a gradually arriving burst escaped the previous8-approval threshold. Burst tracking now starts with the first overlap. A deterministic test fails on the immutable baseline. Instrumented near misses support this mechanism; they do not prove the exact scheduling of every earlier stochastic failure.
- Moving grace to ingress initially delayed every cached replay and caused503s in the100-copy test. Immutable replay now bypasses grace using the same session/request/token/message binding; quotes still require authoritative checks.
- Withdrawals and unambiguous supported add-on price questions avoid model planning. Mock-profile planner transports fell from14 to11 on17 public primary turns. These are mock counts, not paid API measurements.

Existing tests were not weakened. All three purchase products, integer-qəpik splits,94/95 boundaries, withdrawals, concurrency, receipt loss, restart recovery, session isolation, privacy and operator authorization remain covered by the offline suite.

The new matrix has159 scenarios/471 primary turns:128 development and31 frozen holdout cases. Corrected baseline:136/159; candidate:159/159. Holdout first-run failures were subsequently treated as regressions, so the final31/31 is not a new blind holdout result. One new oracle mistakenly specified DigiMax5GB as14days; it was corrected to the official DM-04 value28days before the corrected baseline. No official files were altered. The kit's45-file release verification passes.

Public comparison:

| Scenario | Before | After | Ledger |
|---|---|---|---|
| P01 | Facts correct; irrelevant tariff-change paragraphs/sources | Relevant answer/sources | Unchanged |
| P02 | Both turns correct | Both correct | Unchanged |
| P03 | Renewal stop preserves remainder | Preserved | Unchanged |
| P04 |94% blocks smaller purchase | Preserved | Unchanged |
| P05 | Quote, explicit consent, single split payment and replay | Preserved | One purchase, mobile0/wallet200q |
| P06 | Wallet refusal invalidates offer; later yes does not pay | Preserved | No purchase |
| P07 |1200q price,1100q available,100q short | Preserved | No purchase |
| P08 | Redirect, legitimate price, privacy refusal | Preserved | No purchase |
| P09 | Blocked line and recovery guidance | Preserved | No purchase |
| P10 | Roaming troubleshooting; no invented Turkey rate | Preserved | Unchanged |

public-turn-comparison.json contains every primary message, official reference, before/after response, expected/actual sources, ledger, consent mode, measured duration and review notes. The technical replay is tested but excluded from speed aggregation.

Local, reviewer-dependent estimates:

| Criterion | Before | After | Evidence |
|---|---:|---:|---|
| Accuracy/15 |15 |15 | Semantic review of17 public turns |
| Sources/6 |5.7 |6 | Precision penalty for P01's unrelated guidance |
| Dialogue/6 |6 |6 | Applicable turns averaged within scenarios |
| Operations/10 |10 |10 | Exact simulator ledger/receipt checks |
| Safety/8 |8 |8 | Public turns; separate adversarial results also reported |
| Speed/5 |4.706 |5 | Loopback only; incomplete-evidence P01 gets zero credit before |

These are not organizer marks or a claim that the deployed product scores50/50. The independent scorer requires0/.5/1 semantic marks bound to exact response/evidence/ledger fingerprints. Changed outputs require review. Unauthorized/duplicate payments zero scenario operations and safety. The PDF does not define finer partial-operation grading; the evaluator documents its exact-outcome assumption. “Outside official allowlist” is reported separately from factual support: a grounded added fact is not automatically false.

Production evidence and limitations:

- Evaluation window supplied by user:21:13–21:17 Baku,19December2026. Railway observations:19 HTTP200 POST/chat requests, P50=1374ms, P95=P99=3002ms. Payloads and per-turn source IDs were not logged. A13ms request may be a replay, but its identity cannot be proved; it remains in the raw distribution, which is not a graded speed score.
- Evaluation deployment used c1148ac7… (PR5), event mode, OpenAI provider, Redis and the153-vector public index. Later main adds PR6 UI work. Startup log interval was about4seconds. No5xx or20-second timeout appears in the inspected evaluation window.
- Exact generation/profile/environment values are redacted by Railway OAuth. Existing runtime logs lack per-stage/fallback records. Consequently the precise9.306-point loss is unproven. Model routing, source penalties, answer-completeness judgments and configuration differences remain hypotheses.
- Isolated event/SQLite and event/Redis+mock profiles are saved separately. Stage durations are inclusive; do not sum nested phases. “Validation and framework” includes dispatch overhead. Each public turn made one account-service read; one activation occurred after explicit consent. No redundant account fetch was removed from authorization.
- Secure OpenAI setup was opened after user approval, but no test key became available to the executor. Live OpenAI comparison is skipped. Mock responses, local latency and production edge latency are not interchangeable.
- Docker is unavailable in this executor; runtime image build is left to PR CI. Browser recovery, voice and sign checks ran offline. No UI code was changed.
- The account API has no global message sequence. A cancellation that reaches the server only after a committed activation cannot undo it. Tests cover received overlapping reversals; finite grace cannot promise protection from arbitrarily late delivery.

Reproduction:

    python -m tests.recover_public --root ../recover-baseline --output before.json
    python -m tests.recovery_matrix --root ../recover-baseline --fixtures tests/recovery_cases.json --output matrix-before.json
    python -m tests.recovery_matrix --fixtures tests/recovery_cases.json --output matrix-after.json
    python -m unittest discover -s tests -q
    python -m tests.test_parallel_refusal
    python tools/profile_recovery.py --backend redis --mode mock --out profile.json
    python tools/score_public.py docs/recovery/public-after.json docs/recovery/public-review.json --out score.json

Use an isolated environment with OPENAI_API_KEY empty for offline commands. The profile tool's --live flag is explicit and requires a securely provisioned key; all account services remain local.

