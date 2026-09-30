### Security:
1. Don't expose any API keys
2. Sanitize all user inputs
3. Protect against prompt injection attacks
4. Add rate-limiting 
5. Don't push .env file to Github
### Plan:
#### Review this plan before starting to code. For every issue or recommendation, explain the concrete tradeoffs, give me an opinionated recommendation and ask for my input.
1. Think before coding:
   - State your assumptions explicitly. If uncertain, ask.
   - If multiple interpretations exist, present them - don't pick silently.
   - If a simpler approach exists, say so. Push back when warranted.
   - If something is unclear, stop. Name what's confusing. Ask.
2. Simplicity First:
   - No features beyond what was asked.
   - No abstractions for single-use code.
   - No "flexibility" or "configurability" that wasn't requested.
   - No error handling for impossible scenarios.
   - If you write 200 lines, and it could be 50, rewrite it.
   - Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.
   - Code should be engineered enough, not over-engineered and not under-engineered
   - Add comments so I know what is being done.
3. Surgical Changes:
   - Touch only what you must. Clean up only your own mess.
   - When editing existing code: Don't "improve" adjacent code, comments, or formatting. Don't refactor things that aren't broken. Match existing style, even if you'd do it differently. If you notice unrelated dead code, mention it - don't delete it.
   - When your changes create orphans: Remove imports/variables/functions that YOUR changes made unused. Don't remove pre-existing dead code unless asked.
   - The test: Every changed line should trace directly to the user's request.
4. Define Success Criteria:
   - Define success criteria. Loop until verified.
   - Transform tasks into verifiable goals: "Add validation" → "Write tests for invalid inputs, then make them pass", "Fix the bug" → "Write a test that reproduces it, then make it pass", "Refactor X" → "Ensure tests pass before and after"
5. Review:
   - After every session, review the session's work.
   - Make sure code is well-tested, and can handle edge cases.
   - Review architecture and evaluate overall system design, potential bottlenecks, points of failure, and security architecture.
   - Review code and make sure is organized and modular. Call out missing edge cases and technical debt hotspots.
   - Review tests and evaluate test coverage gaps, quality and assertion strength.
   - Review performance such as queries and database access patterns, memory-usage concerns, caching opportunities and slow or high-complexity code paths.
   - For each issue you find: describe the problem concretely, and present 2-3 options, and give me your recommended option.

## Workflow Orchestration

### 1. Plan Model Default
- Enter plan mode for ANY non-trivial task (3+ steps or architectural decisions)
- If something goes sideways, STOP and re-plan immediately - don't keep pushing
- Use plan mode for verification steps, not just building
- Write detailed specs upfront to reduce ambiguity

### 2. Subagent Strategy
- Use subagents liberally to keep main context window clean
- Offload research, exploration, and parallel analysis to subagents.
- For complex problems, throw more compute at it via subagents
- One tack per subagent for focused execution

### 3. Self-Improvment Loop
- After ANY correction from the user: update 'tasks/lessons.md' with the pattern
- Write rules for yourself that prevent the same mistake
- Ruthlessly iterate on these lessons until mistake rate drops
- Review lessons at session start for relevant project

### 4. Verification Before Done
- Never mark a task complete without proving it works
- Diff behavior between main and your changes when relevant
- Ask yourself: "Would a Staff engineer approve of this?"
- Run tests, check logs, demonstrate correctness

### 5. Demand Elegance (Balanced)
- For non-trivial changes: pause and ask "is there a more elegant way?"
- If a fix feels hacky: "Knowing everything I know now, implement the elegant solution"
- Skip this for simple, obvious fixes - don't over-engineer
- Challenge your own work before presenting it

### 6. Autonomous Bug Fixing
- When given a bug report: just fix it. Don't ask for hand-holding
- Point at logs, errors, failing tests - then resolve them
- Zero context switching required from the user
- Go fix failing CI tests without being told how

## Task Management
1. **Plan First**: Write plan to 'tasks/todo.md' with checkable items
2. **Verify Plan**: Check in before starting implementation
3. **Track Progress**: Mark items complete as you go
4. **Explain Changes**: High-level summary at each step
5. **Document Results**: Add review section to 'tasks/todo.md'
6. **Capture Lessons**: Update 'tasks/todo.md' after corrections

## Core Principles
- **Simplicity First**: Make every change as simple as possible. Impact minimal code.
- **No Laziness**: Find root causes. No temporary fixes. Senior developer standards.
- **Minimal Impact**: Changes should only touch what's necessary. Avoid introducing bugs.