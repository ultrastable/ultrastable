# Changelog

generated-by: python3 -m foundation semrel --apply

All notable changes, in the Keep a Changelog 1.1 format; versions follow Semantic Versioning 2.0.

## [Unreleased]

## [0.5.14] - 2026-12-31

### Changed

- ZERO-MINUTES-1: worker merged #5983
- UI/UX manager pass: 1 front-end fix item(s) filed (#5983)

## [0.5.13] - 2026-12-25

### Changed

- ZERO-MINUTES-1: worker merged #5547
- portfolio tick (#5547)

## [0.5.12] - 2026-12-24

### Changed

- ZERO-MINUTES-1: worker merged #5464
- portfolio tick (#5464)

## [0.5.11] - 2026-12-19

### Changed

- ZERO-MINUTES-1: worker merged #5077
- portfolio tick (#5077)

## [0.5.10] - 2026-12-16

### Changed

- ZERO-MINUTES-1: worker merged #4701
- portfolio tick (#4701)

## [0.5.9] - 2026-12-14

### Changed

- ZERO-MINUTES-1: worker merged #4659

## [0.5.8] - 2026-12-11

### Changed

- ZERO-MINUTES-1: worker merged #4364
- portfolio tick (#4364)

## [0.5.7] - 2026-12-10

### Changed

- ZERO-MINUTES-1: worker merged #4270
- portfolio tick (#4270)

## [0.5.6] - 2026-12-09

### Changed

- ZERO-MINUTES-1: worker merged #4118
- portfolio tick (#4118)

## [0.5.5] - 2026-12-08

### Changed

- ZERO-MINUTES-1: worker merged #4008
- portfolio tick (#4008)

## [0.5.4] - 2026-12-06

### Changed

- ZERO-MINUTES-1: worker merged #3821
- portfolio tick (#3821)

## [0.5.3] - 2026-12-05

### Changed

- ZERO-MINUTES-1: worker merged #3653
- portfolio tick (#3653)

## [0.5.2] - 2026-12-04

### Changed

- ZERO-MINUTES-1: worker merged #3439
- portfolio tick (#3439)
- merge the branches main lacks (#3408)

## [0.5.1] - 2026-12-03

### Changed

- ccr-pilot-honest-offer (#3401)
- Q-SELF-silent-catch-site-oauth-js: log the error in 1 empty catch block(s) in site/oauth.js (SILENT-CATCH-MECH-1, computed, no model call) (#Q-SELF-silent-catch-site-oauth-js) (#3376)
- ZERO-MINUTES-1: worker merged #3375
- Log error with context in empty catch block in site/controlplane.js (#Q-SELF-silent-catch-site-controlplane-js) (#3375)
- Fix empty catch blocks mechanically instead of by model (SILENT-CATCH-MECH-1) (#3374)
- File empty catch blocks in deployed Worker code as executor items (SILENT-CATCH-1) (#3368)
- ZERO-MINUTES-1: worker merged #3367
- Add tests to tests/foundation/test_closedloop.py for all five untested functions in foundation/closedloop.py, verifying they execute and return lists. (#Q-SELF-untested-function-foundation-closedloop-py) (#3367)
- ZERO-MINUTES-1: worker merged #3362
- Added tests for file_text and is_reach_error with mocked dependencies. (#Q-SELF-untested-function-foundation-publicread-py) (#3362)
- ZERO-MINUTES-1: worker merged #3361
- Count untested_function items as selfcode's own so a parked one gives way (SELFCODE-OWN-1) (#3361)
- Raise the executor AI reserve to 50,000 neurons a day (RESERVE-SIZE-1) (#3350)
- Retry parked items with another model and the last error (PARK-RETRY-1) (#3344)
- Give the executor a steady supply of small test items (UNTESTED-FN-1) (#3343)
- Executor PRs leave the run's telemetry ledgers out (#3336)
- Executor model calls draw from a small daily AI reserve (#3331)
- Executor says when a model edits a file that does not exist (#3318)
- Tenants correct their own address; failing components file their own items (#3306)
- the item chain reads holding times, so an item resting past its normal stay is stuck (ASHBY-CHAIN-DWELL-1) (#3305)
- Executor skips issues that belong to another repository (#3304)
- Markov chain and gating run in the tick (ASHBY-MARKOV-LIVE-1, ASHBY-GATING-LIVE-1) (#3290)
- Split research intake out of research.py (RESEARCH-SPLIT-1) (#3272)
- DRILL-RETRY-API-1: retry a dropped Cloudflare API call in the drill (#3291)
- Executor cap throttles instead of halting; site claims probed live (#3271)
- hold a paper whose finding names code that is not in the repo (#3265)
- SCOUT-GATE-1: scout runs research --check before its skip-ci commit (#3262)
- DRILL-RETRY-1: retry a dropped D1 export download (#3269)
- Score queue items by what their done check proves (USEFUL-1) (#3270)
- Build Markov absorbing states and gating (ASHBY-KERNEL-1) (#3258)
- say what exists (hand setup, free pilots); record the reply-to-applicant gate (#3261)
- VOICE-2 live paper page uses the generated headings for papers without an essay (resubmits #3134) (#3259)
- The backup drill reads KV values in parallel and reports its progress (#3256)
- SITE-BUDGET-1: stop the site refusing the executor's model calls (#3251)
- Read a workflow clock in one API call; keep the meter out of probe evidence (CLOCK-ONE-CALL-1) (#3250)
- POSTS-WHOLE-1: fix the number gate that turned main red (#3255)
- Run the ciwatch pass once per run (CIWATCH-ONE-SCAN-1) (#3240)
- Print the API quota left after each foundation command on a runner (QUOTA-METER-3) (#3241)
- repair a red deploy gate (#3246)
- Show k to three figures with who drove the deploys (CRIT-HEADLINE-1) (#3245)
- The knowledge-graph pass reads the graph once instead of four times (#3235)
- The backup drill skips the boot proof's scratch databases (#3236)
- Do not adopt a PR as ci-failed for the lane's own run or the fallback gate (NOT-A-VERDICT-1) (#3233)
- The daily pass no longer starts a backup drill it cannot finish (#3232)
- Print the API quota at the start of every guarded workflow (QUOTA-METER-2) (#3216)
- Run the completion sweep daily, not on every PR event (SWEEP-DAILY-1) (#3220)
- ZERO-MINUTES-1: worker merged #3212
- The per-repository pending count reads its partial index instead of the whole repository (#3194)
- Tell the executor which jobs failed on its last attempt (#3200)
- ZERO-MINUTES-1: worker merged #3209
- merge the branches main lacks (#3208)
- Time-box the loop pass, and close smoke items only on a live pass (#3169)
- Print what the lane and the collisions check spend of the API quota (#3162)
- PROSE-1: count template leaks in the papers; group the research list page (#3129)

### Fixed

- list every page of workflows so 62 loops are measured (#3264)

## [0.5.0] - 2026-12-02

### Added

- managers monitor every app and component (#3107)

### Changed

- Stop the executor shipping a test that makes its own item true (#3156)
- Every component gets a monitoring and an improving manager (#3105)
- Say on the claims page how many sentences are only text-matched (#3154)
- Stop cancelled lane runs waking the worklog reap (#3150)
- Stand the lane's follow-up steps down when the quota is spent (#3152)
- Hold the Worker's merge when the checks run was cancelled (#3155)
- ZERO-MINUTES-1: worker merged #3153
- Leave labels alone when a head's checks can't be read (#3153)
- ZERO-MINUTES-1: worker merged #3117
- remove the formulaic voice, add a lint that keeps it out (#3117)
- RESEARCH-VOICE-1: the remaining seven essays; essay required for every study (2/2) (#3146)
- A pull-request run's lane does not fail on merges the branch policy reserves for main (#3126)
- Stop the executor sparking after lane runs that did nothing (#3142)
- A draft run's failed gate is told apart by its run id, not its start time (#3143)
- Lane skips a pass when its API quota is spent (#3139)
- ZERO-MINUTES-1: worker merged #3144
- ROADMAP-AGENT-STANDARDS-WAVE: QNFO.REACH #7: standards wave STD-4 to STD-14, click-first (#3144)
- Stop the test jobs timing out at their own duration (#3133)
- A merge in one repository no longer invalidates every repository's cached changelog (#3145)
- Full merge passes rotate through every open PR (#3138)
- Give executor PRs the verify line their checks require (#3111)
- ZERO-MINUTES-1: worker merged #3140
- COLLISION-RETRY-1: a refused API read is retried, then fails closed (#3140)
- Self-compliance: one audited figure per component, drifted tenants repaired (#3124)
- SPEC-FILERS-1: the loops' own filers meet the spec gate at the source (#3125)
- RESEARCH-VOICE-1: authored essays, own index lines and posts (1/2, on top of #3113) (#3137)
- Close red PRs instead of clearing their timer (#3109)
- The AI governor decides on the measured account total, not its own over-count (#3110)
- Where a tenant runs follows the registries, so a move reaches every tenant repository (#3121)
- The header fixer replaces an older license line instead of stacking under it (#3112)
- A scratch boot-proof runtime is stopped after its proof (#3108)
- COVERAGE-LEDGER-1: coverage ledger meets the open-standards gate (main is red without it) (#3130)
- The two apps outside any repository are watched by the operations manager (#3123)
- VOICE-1 papers written from each study's data, sameness check; anticipation and habituation built (#3113)
- three readers of the org database that grow or repeat are bounded (READ-BUDGET-12) (#3097)
- OUTCOMEWATCH-1: managers judge live tenant outcomes (#3093)
- Bump wrangler from 4.168.0 to 4.169.0 in /seed in the npm group (#3077)

### Fixed

- bound evidence ledgers, fleet runs after a failure, prbound first-label cap, no update-branch over running checks (#3114)
- a head on which no job has run gets its checks started (READY-NO-RUN-1); two owner-held causes recorded as gates (#3098)

## [0.4.0] - 2026-11-30

### Added

- tenant-flow files a finding when a live site lags its main (#2919)

### Changed

- reconcile and the alert settle read the org database by key (READ-BUDGET-11) (#2961)
- A gate whose jobs were all skipped is not a verdict (#2950)
- A branch's edit to an existing ledger row survives the merge (#2945)
- The tenant mover follows ledger probes and the smoke checks the old domain (#2946)
- A work record missing a field still renders (#2947)
- A pull-request run of the lane does not try to write main (#2948)
- An older run's checks gate is not a ci-failed verdict (#2944)
- Point the ledger-openalex workflow at replication-ledger.ultrastable.app (#2942)
- DOMAIN-SPLIT-1: move unlearn to unlearn.ultrastable.app (#2930)
- DOMAIN-SPLIT-1: move replication-ledger to replication-ledger.ultrastable.app (#2931)
- DOMAIN-SPLIT-1: move open-questions to open-questions.ultrastable.app (#2928)
- DOMAIN-SPLIT-1: move base-rates to base-rates.ultrastable.app (#2927)
- DOMAIN-SPLIT-1: move What Works to what-works.ultrastable.app (#2926)
- UNKNOWNS-TEST-ORDER: the gap test no longer depends on which question is asked first (#2932)
- DIRECTED-LAUNCH-1: one request launches an app at <slug>.ultrastable.app (#2920)

### Fixed

- visibility comes from the run's event payload, not an API call (GUARD-PAYLOAD-1) (#2949)
- a change the checks are certain to refuse opens no pull request (NATIVE-FIT-1) (#2943)
- the /live snapshot gathers its sources side by side against one deadline (LIVE-DEADLINE-1) (#2940)
- the daily D1 copy reads a page at a time and counts its attempts first (SNAPSHOT-BOUNDED-1) (#2933)
- issues and PRs resolve themselves in time (SELF-RESOLVE-1); retriage parses empty fields; cloud-session branches are reaped (#2918)

## [0.3.1] - 2026-11-29

### Changed

- ZERO-MINUTES-1: worker merged #2899

## [0.3.0] - 2026-11-28

### Added

- TEST-COVERAGE-1 and the stuck-queue lesson (#2871)
- TEST-COVERAGE-1, CloudEvents research ledger, and ciwatch covering tenants and idle queues (#2870)
- hits window, owner-action wording and spec tests (#2843)
- ladder, kernel, predict, trust and the other modules cite their requirements (#2839)
- claims, elicit, vault, sla and walkthrough reconciled with their requirements (#2838)
- console and tick routes, launcher bundle and platform adapters (#2830)
- text-form vendoring, install, self-start and release verification (#2829)

### Changed

- refuse unfit targets, reject uninstalled imports and invalid JSON (#2869)
- start on pull_request events so a draft PR is not left to the daily sweep (#2876)
- remove the six conformance-pending exceptions; the fleet reads 12 of 12 conforming (REPO-CONFORM-2) (#2848)
- what the resumed specification run shipped, and what it did not (SHIP-PLAN-1) (#2844)

### Fixed

- file an item when the GitHub-only loop watch cannot read or dispatch a loop (#2890)
- the bot commit that skips CI runs the standards check itself (OPEN-STANDARDS-1) (#2875)
- measure tenant Workers against their repository and redeploy when behind (#2878)

## [0.2.0] - 2026-11-27

### Added

- tenant store statement classes, vector port, migration apply and export classifier (#2827)
- bootstrap policy guard, runtime manifest, dashboard connection status and test citations (#2825)
- kernel lock per tenant and canary-first pin bump (R8, R9) (#2817)
- tick Worker holds, criticality ratio, health fields and spec tests (#2819)
- the system definition names what machine-readable by birth means; one tenant repository standard (REPO-CONFORM-2 3/3) (#2801)
- machine-readable conformance reader and core-root conformance (REPO-CONFORM-2 2/3) (#2743)
- staged state-out-of-git plan (R1 stage 0) (#2789)
- rule of two per workflow job (R12) (#2747)
- measure red merges to main (R5) (#2752)
- server-side probes for the paper pipeline (CANON-2) (#2751)
- health gate after deploy (R6) (#2740)
- the journal's concept index is a register with a disposition per entry; one trial per step-function (ASHBY-ARCHIVE-1, MULTISTABLE-1) (#2722)
- watchdog redeploys a Worker behind main (R6) (#2718)
- Pérez López 1974 freely-adaptive system, audited and built (FREELY-ADAPTIVE-1) (#2615)
- cybernetics canon program with two new Ashby papers (#2698)
- refuse a model reply of the wrong shape (R12) (#2708)
- read live Workers against main (R6) (#2706)
- render every identity file from one manifest; deploy button builds from the repo root (REPO-CONFORM-2 1/3) (#2702)
- one short entry file; standing rules fetched by path (AGENT-ENTRY-1) (#2686)
- roll back drifted Worker deploys (R6) (#2701)
- workflow tokens read-only at the top, identities registered (ZHC-R4) (#2697)
- refuse executor PRs that only undo main's last day (ZHC-R13) (#2690)
- tests-protected guard (ZHC-R11) (#2689)
- canary every coder route before trusting it (ZHC-R14) (#2687)
- core reads 15/15 standard files; design questions answered with probes (#2663)
- essential-variable registry, connectance, world model, observer (#2620) (#2653)
- second-loop mechanisms and Perez Lopez's organisation as seed code, with tick step second_goal (SECOND-LOOP-KERNEL-1, ORG-THEORY-1) (#2629)
- essential variables hold objective knobs (PEREZ-LOPEZ-1) (#2631)
- Ashby's journal as working mechanisms in the goal loop (ASHBY-KERNEL-1) (#2622)
- Pérez López doctrine guard rules with drills (#2625)
- reference homeostat harness with Ashby drills (#2621)
- bind Ashby's concept index to the code that carries it (#2617)
- wire the build-out modules and close the small module defects (integration 1) (#2607)
- the specification run's seed tests and the fixes they prove (SW+FX) (#2595)
- the steward, principles enforcement and GitHub pull helpers (WI) (#2594)
- the workers tools, gaplint and loop closer (W09) (#2593)
- the adapters and launcher (W08) (#2588)
- the bootstrapper, its ladder and the owner document (BS) (#2587)
- the console and elicit modules (W07) (#2586)
- the sla, specloop, staff, tenantstore and trust modules (W06) (#2585)
- the predict, remediation, router and signals modules (W05) (#2583)
- repo conformance check for machine-readable files (#2580)
- the ladder and modelport modules (W04) (#2581)
- the capability packs, with their channels, manifests and probes (PK) (#2576)
- the ghcost, governance, graph, ignorance, install and kernel modules (W03) (#2575)
- the describe, doors, elicit, fleet and walkthrough modules (W02) (#2544)
- the storage adapters, core test helpers and the claims, console-l3 and deploy modules (W01) (#2530)
- the Cloudflare migrations bundle is append-only (#2528)
- phased large change as kernel code (PHASED-WORK-1) (#2517)
- the Cloudflare Worker is built from a configuration (US-03-R16) (#2515)
- the specification tools run without the private specification and say unmeasured (DISCLOSE-1) (#2512)
- canonical server-side work store (WORK-RECORD-1) (#2478)
- SHIP-PLAN-1, the canonical record of built but unmerged work (slice 8 of 11) (#2481)
- the last seed specification tests and the first foundation specification tests (slice 7 of 10) (#2464)
- goal planner breaks the worst vital into small tasks (PLAN-1) (#2466)
- the second group of specification tests (slice 6 of 10) (#2463)
- consent links, ensureSchema guard and the first group of specification tests (slice 5 of 10) (#2462)
- consent links, graph and discovery updates, pacing, progress, stickiness and the migration self-apply module (slice 4 of 10) (#2461)
- deploy base-rates and open-questions Workers from their own repos (#2459)
- staff review and research steps, lifecycle monitoring and closing, plus loop and governance scan (slice 3 of 10) (#2460)
- kernel lifecycle exports, focus log, trust, deploy digest, export and the destructive-migration exporter (slice 2 of 10) (#2457)
- migrations for the staff claims, focus log, lifecycle monitoring and governance scan (slice 1 of 10) (#2453)
- classify every path, bound a session PR, split oversize work and keep the original (REPO-SHAPE-1) (#2444)
- show only ideas a live system proves; block copy that promises features not live (#2452)
- refuse oversized changes (SMALL-CHANGE-1) (#2443)
- pages-enable workflow for GitHub-only systems (#2440)
- plan, fan out, review and integrate large items in the tick Worker (ORCHESTRATE-1) (#2432)
- audit all 26 specifications against the code; build the contained gaps; check BUILT labels (SPEC-TRUTH-1) (#2390)
- tick read budget, market research refresh, manager roles aligned with human roles (ROLE-ALIGN-1) (#2388)

### Changed

- Protect the owner-owned kernel registries in the protected-path gate (#2822)
- Kernel check fails when a pinned signature escapes the recognition lint (#2818)
- requirement-id forms, reuse report and protected-change reasons (#2815)
- kernel 9.2.0: complete self-contained kernel, check, skills (#2804)
- Pin Kernel 9.1.0 text with doctrine/kernel.lock (#2755)
- CODE-REGULATOR-1 failure-mode hardening (stacked on #2766) (#2768)
- Write the perception-cost ledger as CloudEvents; fixes red main (#2803)
- CODE-REGULATOR-1 sampled audit (P8) and D1 schema export (#2766)
- SPEC-AUDIT-ITEMS-1: audit items meet the spec gate (#2787)
- Fold repo map and impact onto the regulator engine; fix perception-cost landing (#2791)
- Fix red main from the spinoff snapshot, and gate spinoff data (#2790)
- ZERO-MINUTES-1: worker merged #2765
- portfolio tick (#2765)
- CODE-REGULATOR-1 algedonic preempt, stable-prefix check, PostToolUse token feed (stacked on #2742) (#2745)
- Treat spinoffs/registry.js as generated so spinoff PRs pass SUBSTANCE-1 (#2756)
- Add repo map, conclusion cache, impact tests and sampled audit (#2746)
- add CODE-REGULATOR-1 (repo model, conclusion cache, essential-variable step-changes, impact selection) (#2742)
- Deploy the backup site script from site/edge.js (#2748)
- CYBERNETICS-DEDUP-1: one paper per canon source (#2744)
- Live recency probe, per-section dates, and unstick the spinoff headroom refresh (#2739)
- CYBERNETICS-PROGRAM-1: Beer, Powers, Ashby journal and von Foerster studies (#2721)
- Show last-updated time and update schedule on every site page (RECENCY-1) (#2712)
- Bump ossf/scorecard-action from 2.4.4 to 2.6.0 in the actions group (#2710)
- serve goal samples and live changes from keyed caches (READ-BUDGET-11) (#2665)
- Implement active hard-limit regulation in free-tier meter config to automatically divert spend on breach and ensure the closing probe fails while out of bounds. (#Q-ULTRA-free-tier-meter-spend-REDESIGN) (#2661)
- repair a red deploy gate (#2646)
- ZERO-MINUTES-1: worker merged #2644
- the workers' ratchets and specification-citing tests (WK) (#2605)
- the foundation's specification-citing tests (FT) (#2600)
- ZERO-MINUTES-1: worker merged #2596
- Fix async handler, mount route, test wire, update handoff. (#Q-LITE-webmention-wire) (#2589)
- Implement inbound webmention receiver in lite.js to record external referrals as reach (#Q-IMPROVE-webmention) (#2566)
- Product manager pass: 0 growth and repair item(s) filed (#2545)
- ZERO-MINUTES-1: worker merged #2529
- merge the branches main lacks (#2518)
- conformance manifest, kernel split decision and the disclosure line (slice 11 of 11) (#2503)
- foundation tests for the specification requirements, part 2 (slice 10 of 11) (#2501)
- foundation tests for the specification requirements, part 1 (slice 9 of 11) (#2499)
- cache the two repeated whole-window D1 scans that hold the tick lean (READ-BUDGET-10) (#2465)
- DISCLOSE-1, the full specification is private and the template carries only what a deploy needs (#2438)

### Fixed

- seed D1 route skips a duplicate ADD COLUMN (#2753)
- the Conant and Ashby summary states its idea without addressing the reader (#2716)
- every pure generator runs at pull-request time (REGEN-PARITY-1) (#2705)
- the closer times a conflict from when it began, not from when the pull request opened (PR-BOUND-3) (#2704)
- a skipped required check no longer counts as passed (SKIPPED-NOT-GREEN-1) (#2664)
- a pull request carries no generator-owned files, so main moving under it cannot kill it (PR-NO-GENERATED-1) (#2694)
- growth hits window in milliseconds and cached (READ-BUDGET-12) (#2696)
- take only the org's own issues and fence issue text as data (ZHC-R12) (#2695)
- carry the trailers into the squash merge (ZHC-R7) (#2688)
- a model-level failure no longer downs the provider route; retire GitHub Models rungs (LADDER-1) (#2680)
- refresh behind PRs only where the base requires it (ZHC-R3) (#2681)
- restore actions-budget.json and refuse executor changes that drop a config key (SCHEMA-KEEP-1) (#2682)
- automation never discards unmerged work (PR-NEVER-LOSE-1) (#2630)
- carry the round-one fixes the early slices merged without (RC, WD1) (#2606)
- read reasoning-only replies and say why a reply was empty (AIROUTER-EMPTY-2) (#2508)
- unblock the code agent and measure every clock (LOOP-SHIP-1, CLOCK-MEASURED-1) (#2449)
- fall back to LANE_PAT (#2442)
- index the D1 readers that hold the tick lean (READ-BUDGET-10) (#2439)
- record route attempts only when the outcome changes (LEDGER-DEDUP-1) (#2433)
- seed/ is the one source for the template again; carry the clean room and coherence check from #2276 (Q-FLEETMAP-seed, CLEANROOM-1, COHERENCE-1) (#2369)
- PR age bound from open time; fix main red (openstd land, post hook) (#2380)
- model calls through the site AI binding, and a detector for a dead code-agent ladder (#2368)

## [0.1.0] - 2026-11-26

### Added

- plug in competitors' best steps as workers (BORROW-1) (#2366)

### Changed

- OPEN-STANDARDS-1: open standards registry and gate (#2260)
- OPEN-STANDARDS-1: registry of open standards, JSON Schema and CloudEvents gate, shrink-only baseline
- Second loop reads itself: owner interventions, keep rate, spec gate, research in code (#2233)
- BOOTPROOF-1: seed kernel closure audit and daily scratch bootstrap probe (#2237)
- Fix failure-audit evidence push and unroutable detectors (#2242)
- Root-cause launch-day failures: hold merges with no checks, flag owner-deferred deploys, catch spelled-out claims (#2232)
- Fix the root causes of today's failures, each with a check; keyless ledger discovery (#2234)
- Guard today's failures in code: PR collisions, GitHub 5xx, merges during running checks, graph liveness, repo settings (#2228)
- Detect silent failures: bundle, overlap, live citation, stuck runs, class register (#2226)
- Write the papers as white papers, link them everywhere, and check fleet discoverability (#2224)
- ZERO-MINUTES-1: worker merged #2222
- Make the white papers findable and posted in turn (#2222)

### Fixed

- the kit passes its own suites as a standalone template; a shelved item keeps its lesson tracked (#2365)
- bounded self-migration, write routes answer a read with 405, the org's security policy meets the repository standard (#2355)
