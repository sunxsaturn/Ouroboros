.PHONY: test validate shellcheck

test: validate
	python -m unittest discover -s tests -v
	find scripts -type f -name '*.sh' -print0 | xargs -0 -r -n1 bash -n
validate:
	python scripts/ci/validate_manifest.py
