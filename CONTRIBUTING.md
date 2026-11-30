# Contributing

This is a single-owner project initially. Changes should remain small, reviewable and testable.

1. Create a feature branch; do not force-push or rewrite `main`.
2. Run `make test` before publishing changes.
3. Keep package lists in `manifests/`; do not scatter package names through shell scripts.
4. Keep host discovery read-only. Test destructive paths only with synthetic data and disposable temporary directories; never target workstation disks or `/mnt/storage`.
5. Update documentation and tests with every behavior change.
6. Never run fork or otherwise untrusted code on the self-hosted runner. Physical CI may run only for allowlisted same-repository branches and owner-authored pull requests guarded by the workflow's repository and actor checks. Do not add issue-comment or `pull_request_target` execution.

The physical workstation is the acceptance target. VM reports retained in the repository are historical context, not milestone acceptance evidence.

Use semantic versioning. Before `1.0.0`, compatibility may evolve, but destructive behavior is never acceptable as an implicit default.
