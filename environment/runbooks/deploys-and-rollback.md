# Deploys and rollback

Owner: platform team. Last reviewed: 2026-10-26 by Wei Chen.

- `main` of `pinecart-web` is what runs in production. Engineers deploy after merging with `deployctl deploy`.
  The deploy train runs at 10:00 UTC on weekdays and ships any merged commits nobody deployed.
- A deploy restarts web-1, web-2, web-3 one by one, 10 s apart, then the email worker. It records: deploy id,
  time, who ran it, the sha, the previous sha, the commits in between, the config diff and the migrations run.
- Every log line from a web host carries `build`, the short sha that host was running.

## Rollback
`deployctl deploy --sha <previous sha>`. Needs approval from a second engineer of the team that owns the change
(see CODEOWNERS), posted in #deploys. A rollback does not undo migrations (`database.md`).

## Revert
For a bad commit that is not the latest, `git revert <sha>` on main and deploy. Prefer this when a deploy
train shipped several commits and only one is bad.

## Flags
Feature flags live in `[flags]` of `config/pinecart.toml`. Turning one off is a commit and a deploy, with the
same approval as a rollback.
