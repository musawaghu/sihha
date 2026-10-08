#!/bin/sh
# One unattended session on the L4 VM (2026-10-06).
#
# Measures the per-list extractor against the single-call one (main at 390ce5e,
# unpacked in ~/sihha_old) on the same 29 notes. If the new code passes the gate
# in compare.py, it runs the full 200 synthetic eval and the 200 real notes.
#
# Everything under ~/sihha/out is numbers only, apart from synthetic examples
# in synthetic200.txt. Real note text stays in data/results/sepsis_br.jsonl.
# Run detached:  setsid nohup sh run_all.sh </dev/null >/dev/null 2>&1 &
set -u
cd ~/sihha
mkdir -p out
log() { echo "$(date -u +%H:%M) $*" >> out/progress.log; }

export SIHHA_LLM_ENDPOINT=http://localhost:11434/v1
export SIHHA_LLM_MODEL=sihha-medgemma
export SIHHA_LLM_TIMEOUT_SECONDS=600
# One salt for both compare runs, so both versions see identical real input.
SIHHA_EXP_SALT="$(openssl rand -hex 32)"
export SIHHA_EXP_SALT
PY="$HOME/sihha/.venv/bin/python"
COMPARE="$HOME/sihha/eval/loop_experiment/compare.py"

# Before the VM's 8h limit stops it, interrupt the 200-note run cleanly: SIGINT
# closes the results file with every finished note in it.
(sleep 27600; pkill -INT -f scripts/run_pipeline.py) &

log "compare: old code"
(cd "$HOME/sihha_old" && SIHHA_DATA_SOURCE=sepsis_br "$PY" "$COMPARE" "$HOME/sihha/diag_ids.txt" \
    --json "$HOME/sihha/out/old.json" > "$HOME/sihha/out/old.txt" 2> "$HOME/sihha/out/old.err")
log "compare: new code"
SIHHA_DATA_SOURCE=sepsis_br "$PY" "$COMPARE" diag_ids.txt --json out/new.json \
    > out/new.txt 2> out/new.err

if "$PY" "$COMPARE" --gate out/old.json out/new.json > out/gate.txt 2>&1; then
    log "gate passed: 200 synthetic"
    "$PY" eval/extraction_eval.py --limit 200 > out/synthetic200.txt 2> out/synthetic200.err
    log "200 real"
    SIHHA_DATA_SOURCE=sepsis_br SIHHA_DEID_SALT="$(openssl rand -hex 32)" \
        "$PY" scripts/run_pipeline.py --input data/sepsis_br/corpus.jsonl \
        --out data/results/sepsis_br.jsonl > out/real200.txt 2> out/real200.err
    log "check"
    "$PY" eval/sepsis_br_check.py --results data/results/sepsis_br.jsonl \
        > out/check.txt 2> /dev/null
else
    log "gate failed: stopping"
fi
log "done"
touch out/ALL_DONE
# An hour to copy the results off, then stop billing for the GPU.
sleep 3600
sudo shutdown -h now
