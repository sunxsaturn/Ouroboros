# Repository governance and main-branch protection

Ouroboros uses `main` as its stable source of truth. The GitHub integration used for this review could not read the repository's administrative branch-protection or ruleset settings, so the presence of active server-side protection has **not been verified**. Check the live setting in GitHub before relying on merge enforcement. If no active ruleset already protects `main`, configure the policy below.

## Recommended ruleset

- Name: `protect-main`
- Enforcement: Active
- Target: `main`
- Require a pull request before merging; set required approvals to zero for this single-maintainer repository.
- Require the Physical CI status check named `validate` to pass.
- Require branches to be up to date before merging.
- Block force pushes and branch deletion.
- Do not allow bypassing the rules, including administrators.

Do not require an approval from the PR author; GitHub does not permit authors to approve their own pull requests. The required `validate` check is produced by the Physical CI workflow.

## Apply the ruleset

Open **Ouroboros → Settings → Rules → Rulesets → New branch ruleset**. Create the ruleset above, save it, then verify that it is Active and targets `main`. Select the `validate` check after it appears in the status-check picker following a successful workflow run.

Physical CI uses the dedicated self-hosted Arch runner. If the runner is offline, the required check stays pending and merging remains blocked. Do not remove the required check to work around an offline runner.

Documentation is not enforcement: confirm the live ruleset in GitHub after saving it.
