# Rules for every session in this repo

The human is building an AI SRE: an agent that investigates incidents at a made-up shop, Pinecart. Read [docs/brief.md](docs/brief.md) first, then the map in [docs/map](docs/map/README.md).

## Never

- The answer key lives outside this repo. Never look for it, never open, list or search any file the human calls the answer key, and never run a script that reads it. Only the human scores with it.
- The incident ids in environment/eval/heldout.txt are the exam. Never open those incident folders unless the human says so in that session.
- Never open, summarise or quote anything inside a held-out incident folder (docs/v0/heldout-ids.txt) unless the human says so in that session. Nothing from those folders may ever go into a prompt, a skill, a runbook, an example or a test fixture.
- Never change anything inside environment/. Copy what you need into tmp/ first.
- Never run a search over environment/ as a whole. Search only inside one visible incident folder, environment/runbooks/ or environment/shop/.
- Never print, log or commit a secret. Keys live in .env, which is never committed.
- Never create accounts, never type passwords or keys. The human does that.
- Never run anything that changes a real system. The only system the product may ever change is the human's own copy of Pinecart, and only after the human approves.
- Do not build anything that is not in an approved Genesis task.

## The time rule

An incident may only be studied with what existed when its first alert fired. Check that a commit is an ancestor of the version that was live then. Commit dates prove nothing. A runbook reviewed after the incident did not exist yet. Logs and numbers are different: everything in that incident's own files may be used.

## How to work here

- Plain words and short sentences. The human must be able to explain every part.
- If the code needs something that is not on the map, stop and change the map first.
- Write the failing test before the code. Never say something works unless you ran it.
- When something breaks, find the root cause first. Never just "fix this".
- No AI name in any commit, branch or pull request.
