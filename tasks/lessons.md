# Lessons

Patterns from corrections, written as rules so the same mistake does not happen twice.
Read at the start of every session (CLAUDE.md, Self-Improvement Loop). Newest first.

---

### Check what is already open before starting repo work
*2026-09-30.* I ran the four Schedule.md jobs and opened six PRs (#9–#14) without checking GitHub first. Draft
PR #8 (2026-09-24, from another machine) already carried an earlier run of the same jobs, including decisions
Musa had approved in review. Three of the new PRs conflicted with it. The local clone hadn't fetched its branch,
and `gh` wasn't installed, so nothing surfaced it.

**Rule:** before any maintenance, cleanup or refactor pass, run `git fetch` and `gh pr list --state all`, and
read any open PR that touches the same ground. Build on it (stack on its branch, or skip what it already does)
rather than redoing it. Treat decisions recorded in a PR description as Musa's decisions.

### Status claims about outside processes come from Musa, not from old docs
*2026-09-29.* The plan said PhysioNet credentialing was "already in flight", and I carried
that forward. It had never started.

**Rule:** anything that depends on a person acting outside the repo — credentialing, data
access requests, portal submissions, purchases, outreach — is unverified until Musa confirms
it in this session. Write it as "waiting on" or "not started", or ask. Do not restate a
doc's claim as fact.

### Tools install user-wide; their output stays out of the repo
*2026-09-29.* The `brag-slim` skill installed itself at project level (`.agents/`,
`.claude/skills/`, `skills-lock.json`). Musa had it reinstalled user-wide instead.

**Rule:** when an installer writes into the working tree, move it to the user/global scope
and gitignore what it generates. A finished asset goes in only beside the source that
rebuilds it, and only after asking.

### Read Design.md before writing any interface code
*2026-09-23.* I built the review dashboard without opening `Design.md` and had to rebuild
the stylesheet and entity markup ("did you build the frontend with the design.md in mind").

**Rule:** open `Design.md` (repo root, capitalised, easy to miss) before touching anything
in `frontend/`. Use its tokens. Where the product needs to deviate, comment the deviation
where it happens.
