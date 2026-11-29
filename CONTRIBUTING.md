# Contributing

This is a single-owner project initially. Changes should remain small, reviewable and testable.

1. Create a feature branch; do not force-push or rewrite `main`.
2. Run `make test` before publishing changes.
3. Keep package lists in `manifests/`; do not scatter package names through shell scripts.
4. Keep host discovery read-only. Put destructive tests only in disposable virtual machines.
5. Update documentation and tests with every behavior change.
6. Do not add self-hosted workflow triggers for pull requests, issue comments, or untrusted branches.

Use semantic versioning. Before `1.0.0`, compatibility may evolve, but destructive behavior is never acceptable as an implicit default.
