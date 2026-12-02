#!/usr/bin/env bash
# LANE-1: one pass over every open PR into main. Idempotent; runs on PR events, check completions and every 10 minutes.
# Draft -> ready, wait for green checks, auto-review, squash merge. Conflicts are escalated, never left to sit.
# SERVER-OWNS-LOOPS-1 (owner, 2026-11-13): a PR this pass cannot merge is adopted before the pass ends (foundation/loopowner.py): one queue item
# with an owner and a closing probe, committed to main for the executor. The lane never hands a PR back to the session that opened it.
# NEEDS-PAT-1 (server-side only): a PR that changes .github/workflows/** cannot be merged with the workflow's built-in token. The lane
# merges it itself, on green and on the exact head commit, when a workflow-capable credential is bound (scripts/lane_credential.py:
# LANE_PAT, or a GitHub App installation token). With none bound it labels the PR needs-pat, leaves it open and says so; it never works
# around the refusal. The owner step and its default are in foundation/data/needs-you.json (lane-credential).
set -uo pipefail
. "$(dirname "$0")/lib-safe.sh"
repo="${GITHUB_REPOSITORY:?}"
here="$(dirname "$0")"
wf_source=$(python3 "$here/lane_credential.py" source) || wf_source=none
wf_token=""; wf_waiting=0; wf_merged=0
echo "lane: workflow credential: $wf_source"
# LANE-QUOTA-1 (2026-12-01): with about 30 pull requests open the workflow token's hourly API quota ran out at 21:45 UTC. Every call then failed,
# the pass read the error text as run ids ("approving run { failed"), and checks on other pull requests died on HTTP 403. The quota read is free.
# A pass that starts with fewer than LANE_QUOTA_FLOOR calls left does nothing and says so; the next pass after the reset does the work.
left=$(gh api rate_limit --jq .resources.core.remaining) || left=""  # an unreadable quota is unmeasured: the pass goes on and its own calls say why
if [[ "$left" =~ ^[0-9]+$ ]] && [ "$left" -lt "${LANE_QUOTA_FLOOR:-60}" ]; then
  echo "::warning::lane: LANE-QUOTA-1: $left API calls left this hour (reset $(gh api rate_limit --jq '.resources.core.reset|todate' || echo unknown)); pass skipped, nothing merged or closed"
  [ -z "${GITHUB_OUTPUT:-}" ] || echo "quota=low" >>"$GITHUB_OUTPUT"  # LANE-QUOTA-2: the workflow's later steps call the same API and stand down too
  exit 0
fi
# QUOTA-METER-1 (2026-12-01): the quota ran out every hour and nothing said which loop spent it. The pass prints what it started and ended with.
echo "lane: QUOTA-METER-1: ${left:-unread} API calls left at the start of the pass"
# LANE-FAST-1: LANE_ONLY_PR restricts the pass to the PR whose checks run is merging it (the checks workflow's lane job); the lane workflow sweeps all.
for n in $(gh pr list -R "$repo" --state open --base main --json number --jq '.[].number'); do
  if [ -n "${LANE_ONLY_PR:-}" ] && [ "$n" != "$LANE_ONLY_PR" ]; then continue; fi
  v=$(gh pr view "$n" -R "$repo" --json isDraft,headRefName,headRefOid,labels,mergeable,updatedAt,files,comments)
  draft=$(jq -r .isDraft <<<"$v"); sha=$(jq -r .headRefOid <<<"$v"); br=$(jq -r .headRefName <<<"$v")
  labels=",$(jq -r '[.labels[].name]|join(",")' <<<"$v"),"; mg=$(jq -r .mergeable <<<"$v")
  case "$labels" in *,hold,*) echo "#$n hold"; continue;; esac
  # HOLD-LABEL-1 (US-33-R13): a comment whose text starts with HOLD: holds here too, as it does in the tick Worker's lane
  if jq -e '[.comments[]? | (.body // "") | select(startswith("HOLD:"))] | length > 0' <<<"$v" >/dev/null; then echo "#$n HOLD"; continue; fi
  # A PR needs the workflow credential when it carries the label or its file list touches a workflow.
  wf=false
  case "$labels" in *,needs-pat,*) wf=true;; esac
  if jq -e '[.files[]?.path|select(startswith(".github/workflows/"))]|length>0' <<<"$v" >/dev/null; then wf=true; fi
  if [ "$draft" = true ]; then
    if gh pr ready "$n" -R "$repo" >/dev/null 2>&1; then echo "#$n marked ready"; else echo "#$n ready failed"; continue; fi
  fi
  if [ "$mg" = UNKNOWN ]; then sleep 4; mg=$(gh pr view "$n" -R "$repo" --json mergeable --jq .mergeable); fi
  if [ "$mg" = CONFLICTING ]; then
    # CONFLICT-CLOSE-1: the lane closes the conflict itself: merge main, resolve the generated files, push, dispatch checks. An executor PR that
    # still cannot merge is closed so its queue item is redone from main. Only a session PR with a real conflict falls through to the label.
    # SERVER-OWNS-LOOPS (OL-PR-NEEDS-PAT): a push by the workflow token onto a PR that needs the workflow credential raises no checks run and moves
    # the head under the sweeper, so the lane leaves refreshing and merging those PRs to the tick Worker sweeper (app installation token).
    if [ "$wf" = true ]; then echo "#$n needs-pat conflict: left to the sweeper"; continue; fi
    cr=$(python3 -m foundation conflicts --pr "$n" --apply 2>&1 | tail -1); echo "#$n conflict pass: $cr"
    case "$cr" in *'"result": "resolved"'*|*'"result": "requeued"'*) continue;; esac
    case "$labels" in
      *,conflict,*) ;;
      *) gh pr edit "$n" -R "$repo" --add-label conflict >/dev/null 2>&1
         gh pr comment "$n" -R "$repo" --body "lane: merge conflict with main. SERVER-OWNS-LOOPS: the server resolves or supersedes it on this pass (queue item OL-PR-$n)." >/dev/null 2>&1;;
    esac
    echo "#$n conflict"; continue
  fi
  # LANE-APPROVE-1 (OL-20261119-1): a PR opened with the workflow token raises a pull_request run that waits in action_required, and that pending run is the
  # required "checks" status, so the merge API keeps answering "checks is expected" although the dispatched run passed. Approve it; the run then reports.
  approved=0
  for rid in $(gh api "repos/$repo/actions/runs?head_sha=$sha&event=pull_request&status=action_required" --jq '.workflow_runs[].id'); do
    [[ "$rid" =~ ^[0-9]+$ ]] || continue  # LANE-QUOTA-1: an error body is not a run id
    if gh api -X POST "repos/$repo/actions/runs/$rid/approve" >/dev/null; then echo "#$n approved pull_request run $rid"; approved=1; else echo "lane: approving run $rid on #$n failed" >&2; echo x >>"$_SAFE_FAILS"; fi
  done
  if [ "$approved" = 1 ]; then echo "#$n pending: its approved run reports next pass"; continue; fi
  # SKIPPED-NOT-GREEN-1: one verdict per check name, the newest run's. A head can carry several runs of one name (a dispatched run and a
  # pull_request run, or a re-run); an old failure a newer run replaced no longer holds the PR, and an old success no longer hides a newer failure.
  # GATE-RUN-ID-1 (2026-12-01, #3141): the draft run's gate can start after the ready run's jobs have started, so start order alone read it as a
  # verdict. The run id in each check's details URL names its workflow run: a failed gate whose own run skipped every job checked nothing.
  runs=$(gh api "repos/$repo/commits/$sha/check-runs?per_page=100" --jq '[.check_runs[]|select(.name!="lane")|.run=(((.details_url // "")|capture("/actions/runs/(?<r>[0-9]+)")|.r) // "")] as $all|([$all[]|select(.name!="checks" and (.status!="completed" or .conclusion!="skipped"))|.run]|unique) as $ran|$all|group_by(.name)|map(max_by(.started_at // ""))|([.[]|select(.name!="checks")|.started_at // ""]|max // "") as $job|([.[]|select(.name!="checks")]|(length>0 and all(.conclusion=="skipped"))) as $none|map(if .name=="checks" and .conclusion!="success" and ((.started_at // "") < $job or $none or (.run != "" and ((.run|IN($ran[]))|not))) then .status="queued"|.conclusion=null else . end)')
  # STALE-GATE-1 (2026-11-30, #2942 and #2932): `checks` is the gate that runs after the parallel jobs. A gate that started before the newest
  # job run belongs to an older run of the workflow (the draft run, whose gate fails without checking anything); the head was labelled
  # ci-failed and handed to the server while its real jobs were still running. Such a gate reads as
  # still pending, so the head is neither failed nor merged until the new gate reports. So does a failed gate whose jobs were all skipped: it
  # checked nothing, and whether a skipped job started before or after it is chance.
  total=$(jq length <<<"$runs")
  pending=$(jq '[.[]|select(.status!="completed")]|length' <<<"$runs")
  bad=$(jq '[.[]|select(.status=="completed" and ((.conclusion|IN("success","neutral","skipped"))|not))]|length' <<<"$runs")
  if [ "$total" -eq 0 ]; then
    age=$(( $(date +%s) - $(date -d "$(jq -r .updatedAt <<<"$v")" +%s) ))
    if [ "$age" -gt 300 ]; then
      if gh workflow run checks.yml -R "$repo" --ref "$br" >/dev/null 2>&1; then echo "#$n dispatched checks"; fi
    fi
    continue
  fi
  # READY-NO-RUN-1 (measured 2026-11-30, #2961): the lane marked a draft ready at 07:09 with the built-in token, which starts no workflow, and
  # the head then carried only the draft run: every job skipped, its gate read as pending by STALE-GATE-1. `bad` was 0, so the branch below
  # that dispatches `checks` never ran and the pull request waited 90 minutes with nothing running. A head on which no job has run and none is
  # running has no run that can give a verdict, so one is started here. With LANE_PAT a draft marked ready on this pass is left to its ready event.
  real=$(jq '[.[]|select(.name!="checks" and (.status!="completed" or .conclusion!="skipped"))]|length' <<<"$runs")
  if [ "$real" -eq 0 ] && [ "$total" -gt 1 ]; then
    if [ -z "${LANE_PAT:-}" ] || [ "$draft" != true ]; then
      if gh workflow run checks.yml -R "$repo" --ref "$br" >/dev/null 2>&1; then echo "#$n dispatched checks"; else echo "lane: dispatching checks on #$n failed" >&2; fi
    fi
    echo "#$n pending: no job has run on this head"; continue
  fi
  if [ "$bad" -gt 0 ] && [ "$draft" = true ]; then
    # SKIPPED-NOT-GREEN-1: this pass marked it ready, and the runs its head has so far saw a draft: their `checks` gate failed without
    # checking anything, which is not a ci-failed verdict. The run that gives one starts by the ready event when a workflow-capable
    # credential marked it ready, else it is dispatched here; the next pass reads its result.
    if [ -z "${LANE_PAT:-}" ]; then
      if gh workflow run checks.yml -R "$repo" --ref "$br" >/dev/null 2>&1; then echo "#$n dispatched checks"; else echo "lane: dispatching checks on #$n failed" >&2; fi
    fi
    echo "#$n pending: marked ready this pass"; continue
  fi
  if [ "$bad" -gt 0 ]; then
    case "$labels" in
      *,ci-failed,*) ;;
      *) gh pr edit "$n" -R "$repo" --add-label ci-failed >/dev/null 2>&1
         gh pr comment "$n" -R "$repo" --body "lane: a check failed on ${sha:0:7}. SERVER-OWNS-LOOPS: the server repairs or supersedes it on this pass (queue item OL-PR-$n)." >/dev/null 2>&1;;
    esac
    echo "#$n ci-failed"; continue
  fi
  if [ "$pending" -gt 0 ]; then echo "#$n pending"; continue; fi
  # GREEN-GUARD-1: other check-runs can be done while the full suite has not started or has not passed (#595, #596 merged that way). Never merge without it.
  if [ "$repo" = "ultrastable/ultrastable" ] && [ "$(jq '[.[]|select(.name=="checks" and .conclusion=="success")]|length' <<<"$runs")" -eq 0 ]; then
    echo "#$n waiting: the full checks suite has not passed on ${sha:0:7}"; continue
  fi
  case "$labels" in
    *,ci-failed,*|*,conflict,*) gh pr edit "$n" -R "$repo" --remove-label ci-failed --remove-label conflict >/dev/null 2>&1;;
  esac
  merge_token="${GH_TOKEN:-}"
  if [ "$wf" = true ]; then
    if [ "$wf_source" = none ] && [ "${GITHUB_EVENT_NAME:-}" != pull_request ] && python3 "$here/../tools/lane_worker_merge.py" "$n" "$sha"; then
      # LANE-WORKER-MERGE-1: only from the lane workflow (its OIDC token names refs/heads/main; a pull_request run's token does not). No stored credential, but the tick Worker holds the org GitHub App (workflows: write) and merged it on the exact head.
      wf_merged=$((wf_merged+1)); echo "#$n merged (needs-pat, by the tick Worker app, head ${sha:0:7})"; continue
    fi
    if [ "$wf_source" = none ]; then
      case "$labels" in *,needs-pat,*) ;; *) gh pr edit "$n" -R "$repo" --add-label needs-pat >/dev/null 2>&1;; esac
      wf_waiting=$((wf_waiting+1))
      echo "#$n needs-pat: green on ${sha:0:7}, not merged: no workflow-capable credential is bound (LANE_PAT, or LANE_APP_ID with LANE_APP_PRIVATE_KEY). Default in effect: it stays open."
      continue
    fi
    if [ -z "$wf_token" ]; then
      if ! wf_token=$(python3 "$here/lane_credential.py" token) || [ -z "$wf_token" ]; then
        echo "#$n needs-pat: the $wf_source credential is bound but gave no token (see the line above); not merged"; echo x >>"$_SAFE_FAILS"; wf_token=""; continue
      fi
      # A token minted at run time is not a stored secret, so the runner is told to mask it. LANE_PAT is a stored secret and already masked.
      if [ "$wf_source" = github-app ]; then echo "::add-mask::$wf_token"; fi
    fi
    merge_token="$wf_token"
  fi
  if [ -n "${ANTHROPIC_API_KEY:-}" ]; then
    rv=$(gh pr diff "$n" -R "$repo" 2>/dev/null | python3 "$(dirname "$0")/llm_review.py"); rc=$?
    if [ "$rc" -eq 2 ]; then
      gh pr edit "$n" -R "$repo" --add-label hold >/dev/null 2>&1
      gh pr comment "$n" -R "$repo" --body "$rv"$'

lane: held on a High finding. SERVER-OWNS-LOOPS: the server lands a superseding change without the finding and closes this one (queue item OL-PR-'"$n"').' >/dev/null 2>&1
      echo "#$n held by llm-review"; continue
    fi
  fi
  gh pr review "$n" -R "$repo" --approve --body "auto-review: all checks green on ${sha:0:7} (secret scan, workflow lint, repo verify)." >/dev/null 2>&1 || true
  # A concurrent lane pass already merging this PR is a benign race, not a degraded run: call gh directly so it is not counted.
  if out=$(GH_TOKEN="$merge_token" timeout "${GH_TIMEOUT:-60}" "$_GH_BIN" pr merge "$n" -R "$repo" --squash --delete-branch --match-head-commit "$sha" 2>&1); then
    if [ "$wf" = true ]; then wf_merged=$((wf_merged+1)); echo "#$n merged (needs-pat, with the $wf_source credential, head ${sha:0:7})"; else echo "#$n merged"; fi
    # DEPLOY-1: merges made with GITHUB_TOKEN never fire push workflows, so the lane dispatches the deploy itself when the PR touched deployable paths.
    if gh pr diff "$n" -R "$repo" --name-only 2>/dev/null | grep -qE '^(site/|seed/analytics/|deploy/deploy-site\.mjs)'; then
      gh workflow run deploy-site.yml -R "$repo" --ref main >/dev/null 2>&1 && echo "#$n dispatched deploy-site"
    fi
    # DEPLOY-ALL-1: the tick and dashboard Workers and the code-agent Worker deployed only by hand or by a person's own push; the lane dispatches them too.
    if gh pr diff "$n" -R "$repo" --name-only 2>/dev/null | grep -qE '^(seed/worker/|seed/analytics/|seed/bootstrap/questions\.json|seed/autonomy/|dashboard/|doctrine/topology\.json|deploy/deploy-workers\.mjs)'; then
      gh workflow run deploy-workers.yml -R "$repo" --ref main >/dev/null 2>&1 && echo "#$n dispatched deploy-workers"
    fi
    if gh pr diff "$n" -R "$repo" --name-only 2>/dev/null | grep -qE '^(seed/worker/src/codeagent\.js|deploy/agents-worker\.js|deploy/deploy-system\.mjs|doctrine/system\.json|doctrine/code-agents\.json)'; then
      gh workflow run deploy-system.yml -R "$repo" --ref main >/dev/null 2>&1 && echo "#$n dispatched deploy-system"
    fi
  else
    echo "#$n merge failed: $out"
    case "$out" in *"already in progress"*|*"already merged"*) continue;; esac
    # PR-RUN-POLICY-1 (2026-12-01, the lane check of #3120): a pull_request run holds only GITHUB_TOKEN, which the branch policy refuses for main;
    # the lane workflow on main merges the same pull request with its own credential. The refusal is that design working, not a failed run.
    if [ "${GITHUB_EVENT_NAME:-}" = pull_request ]; then
      case "$out" in *"base branch policy prohibits the merge"*) echo "#$n left for the lane workflow on main (a pull_request run may not merge)"; continue;; esac
    fi
    echo x >>"$_SAFE_FAILS"
    case "$out" in *workflow*) gh pr edit "$n" -R "$repo" --add-label needs-pat >/dev/null 2>&1;; esac
  fi
done
# PR-BOUND-1: a PR the pass above could not merge or repair is closed past its bound (branch kept), so none waits for hours.
python3 -m foundation prbound --apply || echo "prbound failed (rc $?)"
# PR-NEVER-LOSE-1: a pull request automation closed that main still lacks is reopened once, when it no longer conflicts (foundation/prsafe.py)
python3 -m foundation prsafe --recover --apply || echo "prsafe recover failed (rc $?)"
echo "lane: needs-pat merged=$wf_merged waiting=$wf_waiting credential=$wf_source"
# SERVER-OWNS-LOOPS: adopt what is still open and not mergeable and commit the queue items to main, so the executor sees them on its next run
# (it starts from every finished lane). Runs only inside the lane workflow, or where LANE_ADOPT=1 is set by another server-side host.
if [ "${GITHUB_WORKFLOW:-}" = lane ] || [ "${LANE_ADOPT:-}" = 1 ]; then
  # MERGE-AUDIT-1: a merge by any path this script cannot gate (a session's own token) is audited here and filed as an item the adoption commit carries
  (cd "$(dirname "$0")/.." && python3 -m foundation mergeaudit --apply >/dev/null) || { echo "lane: merge audit failed" >&2; echo x >>"$_SAFE_FAILS"; }
  # SAMPLE-AUDIT-1: a risk-weighted sample of the day's merges (every protected-path PR) becomes a Q-AUDIT item for a clean-context reviewer
  (cd "$(dirname "$0")/.." && python3 -m foundation sampleaudit --apply >/dev/null) || { echo "lane: sample audit failed" >&2; echo x >>"$_SAFE_FAILS"; }
  # PERCEPT-COST-1: weekly, no model calls: does the repo map cut the reading an agent does? Appends ops/perception-cost.jsonl
  (cd "$(dirname "$0")/.." && python3 -m foundation perceptcost --run --apply --due >/dev/null) || { echo "lane: perception cost failed" >&2; echo x >>"$_SAFE_FAILS"; }
  # RULES-1: every standing rule's runtime probes run (at most every interval_h); a violation files Q-RULE-* and runs its fix; status feeds the owner ops view
  (cd "$(dirname "$0")/.." && python3 -m foundation rules --run --apply --due >/dev/null) || { echo "lane: rules run failed" >&2; echo x >>"$_SAFE_FAILS"; }
  if [ -n "${DASHBOARD_URL:-}" ] && [ -n "${FLEET_TOKEN:-}" ]; then
    (cd "$(dirname "$0")/.." && python3 scripts/dashboard_snapshot.py >/dev/null && curl -fsS -o /dev/null -X POST "$DASHBOARD_URL/api/fleet/snapshot" -H "authorization: Bearer $FLEET_TOKEN" -H 'content-type: application/json' --data-binary @dashboard/snapshot.json) || { echo "lane: snapshot publish failed" >&2; echo x >>"$_SAFE_FAILS"; }
  else
    echo "lane: DASHBOARD_URL or FLEET_TOKEN not bound; rules status is committed, not published"
  fi
  root="$(cd "$here/.." && pwd)"
  if (cd "$root" && python3 -m foundation loopowner --adopt --apply); then
    # MEMORY-REFRESH-1: record merged work in the project memory before it goes stale and fails every pull request's memory check
    (cd "$root" && python3 scripts/memory_refresh.py) || echo "lane: memory refresh failed" >&2
    # PR-RUN-NO-MAIN-WRITE-1 (2026-11-30, the `lane` job on #2932): the main writer accepts a run's token only when its ref is refs/heads/main
    # (seed/worker/src/maincommit.js). The `lane` job in checks.yml runs on a pull_request event, so its commit was answered 404 five times, the
    # direct push was refused by the ruleset (GH013) and the job went red on a pull request whose own checks were green. Such a run leaves the
    # adoption commit to the lane workflow, which runs on main.
    if [ -n "${GITHUB_REF:-}" ] && [ "$GITHUB_REF" != refs/heads/main ]; then
      echo "lane: this run's ref is $GITHUB_REF; the adoption commit is left to the lane workflow on main"
    elif [ -n "$(git -C "$root" status --porcelain docs/issues docs/PROJECT-MEMORY.md ops/rules ops/perception-cost.jsonl dashboard/snapshot.json)" ]; then
      git -C "$root" config user.name "ultrastable-lane"; git -C "$root" config user.email "actions@users.noreply.github.com"
      # LANE-DASHBOARD-1: the adoption items change the issue count the dashboard carries; rebuild it in the same commit, or main fails its own stale check
      (cd "$root" && python3 scripts/build_dashboard.py >/dev/null) || echo "lane: dashboard rebuild failed" >&2
      git -C "$root" add docs/issues site/dashboard-data.js docs/PROJECT-MEMORY.md ops/rules ops/perception-cost.jsonl dashboard/snapshot.json
      git -C "$root" commit -q -m "lane: server-owned loops (SERVER-OWNS-LOOPS-1)"
      pushed=0
      for try in 1 2 3 4 5; do
        if git -C "$root" pull --rebase --autostash -q origin main && (cd "$root" && python3 tools/push_main.py); then pushed=1; break; fi  # MAIN-WRITER-1: main is protected, the App writes it
        # LANE-REBASE-1: main moved under the commit and a generated file (the dashboard, the memory) conflicted; a half-finished rebase made every later pull fail
        # ("unmerged files", run 1061). Leave no rebase behind, restart from main and redo the adoption on top of it: it is idempotent and regenerates the files.
        git -C "$root" rebase --abort || echo "lane: no rebase to abort"
        git -C "$root" fetch -q origin main && git -C "$root" reset -q --hard origin/main || { echo "lane: reset to main failed" >&2; break; }
        (cd "$root" && python3 -m foundation loopowner --adopt --apply && python3 scripts/memory_refresh.py && python3 scripts/build_dashboard.py >/dev/null) || echo "lane: redo on fresh main failed" >&2
        git -C "$root" add docs/issues site/dashboard-data.js docs/PROJECT-MEMORY.md ops/rules ops/perception-cost.jsonl dashboard/snapshot.json
        git -C "$root" diff --cached --quiet && { echo "lane: adoption already on main"; pushed=1; break; }
        git -C "$root" commit -q -m "lane: server-owned loops (SERVER-OWNS-LOOPS-1)"
        sleep $((try * 3))
      done
      if [ "$pushed" = 1 ]; then
        echo "lane: adoption items committed to main"
      else
        echo "lane: adoption items not pushed" >&2; echo x >>"$_SAFE_FAILS"
      fi
    fi
  else
    echo "lane: loopowner adopt failed" >&2; echo x >>"$_SAFE_FAILS"
  fi
fi

end_left=$(gh api rate_limit --jq .resources.core.remaining) || end_left=unread
echo "lane: QUOTA-METER-1: pass ended with $end_left API calls left (started with ${left:-unread})"
safe_exit
