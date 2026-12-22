#!/usr/bin/env bash
# Run each stage's tests. Extra arguments are passed to pytest.
# Set PYTHON to use an interpreter other than the repo's .venv.
set -u

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)" || exit 1
python="${PYTHON:-$root/.venv/bin/python}"
failed=()

# One process per stage: stages reuse the same top-level package names (db, data, registry).
for stage in 01-db 03-ml 04-optimizer 05-api scripts; do
    if [ -z "$(find "$root/$stage/tests" -name 'test_*.py' 2>/dev/null)" ]; then
        echo "$stage: no tests"
        continue
    fi
    echo "$stage: running tests"
    (cd "$root/$stage" && "$python" -m pytest -q tests "$@") || failed+=("$stage")
done

if [ "${#failed[@]}" -gt 0 ]; then
    echo "failed: ${failed[*]}"
    exit 1
fi
