1. Run a maintenance pass on this repo. Look for: dependencies with known advisories, config that no longer
matches what the code expects, TODO and FIXME comments older than 90 days, and docs that reference functions or
endpoints that have since
changed. Do not refactor anything. Open one draft PR per category. If a category has nothing worth changing, say so
and skip it.

2. Sweep this repo for dead code. Find exported functions, components, routes, env vars, and feature
flags that nothing references. Include anything referenced only by its own tests. Check dynamic imports and string-based
references
before you call something dead. Rank findings by confidence. Open a draft PR that deletes only the high-confidence
items. List everything else in the PR description so I can decide.

3. Run a test coverage pass on this repo. Find untested paths where a failure would cost something real:payments, auth,
data writes, anything touching money or user records. Ignore total coverage percentage as a target. Write tests for the
top 3 gaps. Assert on actual output. No snapshot tests. No tests that only check whether a function was called. Open one
draft PR.

4. Run the abstraction police on this repo. Find logic written more than twice in different shapes. Example:the same
date formatting in four files, or two versions of the same fetch wrapper that have drifted apart. Also flag the
opposite, abstractions with a single caller that should be inlined. For each finding, show the duplicated versions side
by side and the single version you would replace them with. Open a draft PR for the top 2 only. Leave the rest as a
checklist in the PR description.