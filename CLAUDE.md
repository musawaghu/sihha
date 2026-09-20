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
