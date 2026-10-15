---
name: bolt-demo-reset
description: >-
  Reset the Bolt demo to its starting state after a demo run merged its
  feature into mi-bolt: revert PR, wait for stable, empty the stable database,
  restart commerce, retire the run's leftovers, check. Use when asked to reset,
  roll back or undo a Bolt demo run (MIM-74 step 8). Developers only (Greg or
  Gábor), in their own local session; Pixi never runs it.
---

# Bolt demo reset

Puts `mimukodik/mi-bolt` and the stable demo (`bolt.mimukodik.hu`) back to
where a demo run starts (MIM-74 step 0) after a run merged its feature.
Owner issue: MIM-468.

This is a developer's operation: Greg or Gábor runs it from their own local
session, and it lives in the overlay's `local-skills/`, which sandboxes do not
receive. Pixi does not do any part of it, the revert PR included.

A revert alone is not enough. Liquibase only applies changesets forward: the
revert removes the feature's changeset file, but the stable database keeps its
columns, its `DATABASECHANGELOG` row and the data the run changed, and the
next run's changeset with the same number then fails at boot. The commerce
image fills an empty database at boot (migrations, catalogue, admin, demo
access, smoke canary), so the reset empties it once the reverted build is
live. Stock comes back as in `data/catalog/catalog.json`; anything set by
hand on stable is gone.

## Needs

- The developer's own `gh` login with write access to `mimukodik/mi-bolt`,
  `jq`, and `kubectl` with the `berek` context. Without the context, stop and
  say so; do not borrow anyone else's access.
- The developer merges the revert, and says go in the session before step 3:
  it deletes the stable data. The agent never merges.

## Steps

1. **Revert PR.** Take the run's PR from its BOLT issue and read
   `gh pr view <N> -R mimukodik/mi-bolt --json mergeCommit,headRefName,title`.
   On a branch from `main` named `<developer>/mim-74-reset-pr-<N>`, run
   `git revert --no-commit -m 1 <merge commit>`; drop `-m 1` for a squash
   commit. On a conflict, stop and report. Commit and title it
   `chore: revert <the PR's subject, without its BOLT id> (MIM-74)`, so Linear
   does not tie it to the run's issue, and deliver it with berek-delivery
   (`pr-open --issue MIM-74`, its review and ready rules) under the
   developer's own login: their GitHub login as `--expected-actor`, the
   developer as `--requester`. berek-delivery's Pixi-credential fallback does
   not apply; without the developer's access, stop. The `Execution agent:
   Pixi` line `pr-open` writes is the house's fixed agent credit, not the bot.
   `check-liquibase-changelog.py --base origin/main` fails on it by design,
   because it deletes an applied changeset; say so in the PR.
2. **Wait until stable runs the revert.** After the merge, Publish Candidate
   publishes a chart and Flux upgrades within a few minutes. Nothing else may
   merge to mi-bolt `main` until step 5 passes. Run this gate, and run it
   again right before step 3:

   ```sh
   kubectl --context berek -n bolt get helmrelease mi-bolt \
     -o jsonpath='{.status.history[0].status}'          # deployed
   live=$(kubectl --context berek -n bolt get cm mi-bolt-mi-bolt-candidate \
     -o jsonpath='{.data.__candidate\.json}' | jq -r .headSha)
   git -C <mi-bolt> fetch -q origin main
   git -C <mi-bolt> merge-base --is-ancestor <revert merge commit> "$live"
   kubectl --context berek -n bolt rollout status deploy/mi-bolt-mi-bolt-commerce
   gh run list -R mimukodik/mi-bolt --branch main --limit 20 \
     --json status,workflowName --jq '.[] | select(.status != "completed")'
   ```

   Continue only when the release is `deployed`, the live commit contains the
   revert, the rollout is complete and no run on `main` is queued or in
   progress (a release landing mid-wipe would start a pod on the old schema).
   A feature build that restarts on an empty database re-applies its
   changeset. One exception: if the reverted build cannot start against the
   feature's schema (a dropped, renamed or retyped column or table), its
   release fails and never becomes ready. Then step 3 is the fix, still only
   on the developer's go; it stops every commerce pod first, the feature
   build's included, and afterwards
   `flux reconcile helmrelease mi-bolt -n bolt --context berek --force` clears
   the failed release.
3. **Wipe the stable database** (after the developer's go). Stable data is
   demo data and is not kept: the image rebuilds it. Save the block as a file
   and run it with `bash <file>`; its guards rely on bash and do not hold in
   zsh or when pasted line by line. Commerce is stopped while the database is wiped, and
   the trap starts it again whatever happens:

   ```bash
   #!/usr/bin/env bash
   set -euo pipefail
   k() { kubectl --context berek -n bolt "$@"; }
   sel=app.kubernetes.io/instance=mi-bolt,app.kubernetes.io/component=commerce
   n=$(k get deploy mi-bolt-mi-bolt-commerce -o jsonpath='{.spec.replicas}')
   [ "$n" -gt 0 ] || n=1   # a rerun after a failed attempt finds 0
   trap 'k scale deploy/mi-bolt-mi-bolt-commerce --replicas="$n"' EXIT
   k scale deploy/mi-bolt-mi-bolt-commerce --replicas=0
   k wait --for=delete pod --timeout=180s -l "$sel"
   [ -z "$(k get pod -l "$sel" -o name)" ] || { echo "commerce still running"; exit 1; }
   kubectl --context berek -n bolt-system exec -i bolt-postgres-1 -c postgres -- \
     psql -X -v ON_ERROR_STOP=1 -1 -d mibolt <<'SQL'
   SET lock_timeout = '10s';
   DROP SCHEMA public CASCADE;
   CREATE SCHEMA public AUTHORIZATION mibolt;
   GRANT USAGE ON SCHEMA public TO PUBLIC;
   SQL
   ```

   Then wait for
   `kubectl --context berek -n bolt rollout status deploy/mi-bolt-mi-bolt-commerce`.
   Wipe the schema, not the database: the app's login cannot create
   databases (`createdb: false` in berek
   `infrastructure/configs/bolt-postgres.yaml`), so a dropped `mibolt` stays
   gone. Never `DROP OWNED BY mibolt`: `mibolt` owns `public`, so that drops
   the schema without recreating it. Touch only `mibolt`; the preview
   databases share the cluster.
4. **Retire the run's leftovers.**
   - Delete the run's head branch and the revert's branch with
     `git push origin --delete <branch>`; the repository keeps merged
     branches. If the git shim refuses, report it.
   - List the run's other open PRs carrying the `preview` label for the
     developer; closing one frees its preview slot.
   - List the run's BOLT issue, HLD and recap for the developer to cancel or
     archive. An open issue or plan for the same story invites the next run
     to edit it instead of creating a new one (BER-716).
5. **Check the starting state.**

   ```sh
   git -C <mi-bolt> rev-parse origin/main
   kubectl --context berek -n bolt get cm mi-bolt-mi-bolt-candidate \
     -o jsonpath='{.data.__candidate\.json}' | jq -c '{headSha, images}'
   kubectl --context berek -n bolt get helmrelease mi-bolt \
     -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
   kubectl --context berek -n bolt-system exec bolt-postgres-1 -c postgres -- \
     psql -X -At -d mibolt \
     -c "select id from databasechangelog order by orderexecuted desc limit 1" \
     -c "select p.slug, sum(v.stock) from product p join product_variant v on v.product_id = p.id where p.featured and p.archived_at is null group by p.slug order by 1" \
     -c "select (select count(*) from product), (select count(*) from admin_user), (select count(*) from demo_user)" \
     -c "select nspacl from pg_namespace where nspname = 'public'"
   gh pr list -R mimukodik/mi-bolt --label preview
   ```

   Expect:
   - The live commit is `main`'s head, and the release is Ready (`True`).
   - The last changeset is the last file in
     `backend/services/commerce/src/main/resources/db/changelog/changes/` on
     `main`.
   - The featured products and their stock match `data/catalog/catalog.json`.
   - There are as many products as the catalogue holds plus the smoke
     canary, one admin user and one demo user.
   - The ACL is `{mibolt=UC/mibolt,=U/mibolt}`.
   - No PR with the `preview` label is left from the run.

   Then open `bolt.mimukodik.hu` in a browser with the demo password from
   MIM-74 step 0: the featured phones show, none sold out.

Post the output of step 5, the revert PR and the `date -u` time as one
top-level comment on MIM-74. Anything that did not match is the report, not a
footnote.
