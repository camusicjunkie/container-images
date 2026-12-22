# Issue tracker: GitHub

Issues and specs for this repo live as GitHub issues on `camusicjunkie/container-images`. Use `gh api` (GitHub's REST API) for every operation: it works both locally and in Claude Code cloud sessions, where `gh issue`, `gh pr` and other GraphQL-backed `gh` commands are refused.

Below, `R` stands for `repos/camusicjunkie/container-images`.

## Conventions

- **Create an issue**: `gh api R/issues -f title="..." -f body="$(cat <<'EOF' ... EOF)"`. Add labels with one `-f 'labels[]=<label>'` per label. The response's `.number` is the `#number`; `.id` is the **database id** that sub-issue and blocking calls need.
- **Read an issue**: `gh api R/issues/<n> --jq '{number, title, body, state, labels: [.labels[].name]}'`, then its comments with `gh api 'R/issues/<n>/comments?per_page=100' --jq '.[].body'`.
- **List issues**: `gh api -X GET R/issues -f state=open -f per_page=100 -f labels=<label> --jq '.[] | select(.pull_request | not) | {number, title, labels: [.labels[].name]}'`. This endpoint returns pull requests too, so keep the `select(.pull_request | not)` filter. Page with `-f page=2`, `-f page=3`... rather than `--paginate`, which can stop after the first page.
- **Make an issue a sub-issue of a parent**: `gh api R/issues/<parent>/sub_issues -F sub_issue_id=<child-db-id>`. Without sub-issues, put `Part of #<parent>` at the top of the child body.
- **Blocking**: GitHub's **native issue dependencies**, the canonical, UI-visible representation. Add an edge with `gh api R/issues/<child>/dependencies/blocked_by -F issue_id=<blocker-db-id>`, where `<blocker-db-id>` is the blocker's database id (`gh api R/issues/<n> --jq .id`, _not_ the `#number` or `node_id`). Where dependencies aren't available, fall back to a `Blocked by: #<n>, #<n>` line at the top of the child body. A ticket is unblocked when every blocker is closed.
- **Count open blockers**: `gh api R/issues/<n> --jq .issue_dependencies_summary.blocked_by` (open blockers only; 0 means startable).
- **Comment on an issue**: `gh api R/issues/<n>/comments -f body="..."`.
- **Apply / remove labels**: `gh api R/issues/<n>/labels -f 'labels[]=<label>'` / `gh api -X DELETE R/issues/<n>/labels/<label>`.
- **Assign**: `gh api R/issues/<n>/assignees -f 'assignees[]=<login>'`. REST has no `@me`; get the login with `gh api user --jq .login`.
- **Close**: post the explanation as a comment first, then `gh api -X PATCH R/issues/<n> -f state=closed`. For `wontfix`, add `-f state_reason=not_planned`.
- **Create a label**: `gh api R/labels -f name=<label> -f color=<hex>`.

File issues only into `camusicjunkie/container-images`. Never file into `mattpocock/skills` (the repo these skills come from).

## Pull requests as a triage surface

**PRs as a request surface: no.** _(Set to `yes` if this repo treats external PRs as feature requests; `/triage` reads this flag.)_

When set to `yes`, PRs run through the same labels and states as issues:

- **Read a PR**: `gh api R/pulls/<n> --jq '{number, title, body, user: .user.login}'`, its comments with `gh api 'R/issues/<n>/comments?per_page=100'`, and the diff with `gh api R/pulls/<n> -H 'Accept: application/vnd.github.diff'`.
- **List external PRs for triage**: `gh api -X GET R/pulls -f state=open -f per_page=100 --jq '.[] | select(.author_association | IN("OWNER","MEMBER","COLLABORATOR") | not) | {number, title, author: .user.login, author_association, labels: [.labels[].name]}'`.
- **Comment / label / close**: the issue endpoints above work on PR numbers too; close a PR with `gh api -X PATCH R/pulls/<n> -f state=closed`.

GitHub shares one number space across issues and PRs, so a bare `#42` may be either: `gh api R/issues/42` answers for both, and a `pull_request` key in the response means it's a PR.

## When a skill says "publish to the issue tracker"

Create a GitHub issue.

## When a skill says "fetch the relevant ticket"

Read it as in **Read an issue** above.

## Wayfinding operations

Used by `/wayfinder`. The **map** is a single issue with **child** issues as tickets.

- **Map**: a single issue labelled `wayfinder:map`, holding the Notes / Decisions-so-far / Fog body. Create it with `-f 'labels[]=wayfinder:map'`.
- **Child ticket**: an issue linked to the map as a GitHub sub-issue (see **Make an issue a sub-issue of a parent**). Labels: `wayfinder:<type>` (`research`/`prototype`/`grilling`/`task`). Once claimed, the ticket is assigned to the driving dev.
- **Blocking**: see **Blocking** under Conventions.
- **Frontier query**: list the map's open sub-issues with no assignee and no open blocker, in map order; the first wins. `gh api 'R/issues/<map>/sub_issues?per_page=100' --jq '.[] | select(.state == "open" and (.assignees | length) == 0 and .issue_dependencies_summary.blocked_by == 0) | "#\(.number) \(.title)"'`.
- **Claim**: assign the ticket to the driving dev (see **Assign**), the session's first write.
- **Resolve**: post the answer as a comment, close the issue, then add a context pointer (gist + link) under the map's `## Decisions so far` heading.
