#!/usr/bin/env bash
# try.sh <adapter.py> <variant> [runs]: start the tool, run the flow with the checker, print one line per run, stop it.
# Columns of the pass string: read navigate form wait dialog screenshot embed.
a=$1; v=${2:-}; n=${3:-3}; base=${BENCH_BASE:-http://127.0.0.1:8931}; o=out/$(basename "$a" .py)-${v:-default}; mkdir -p "$o"
python3 "$a" start $v --out "$o" --base "$base" || { echo "start failed"; tail -5 "$o/daemon.log" 2>/dev/null; exit 1; }
for i in $(seq 1 "$n"); do
  curl -s -X POST "$base/__run/new" > "$o/run.json"; s=$(date +%s.%N)
  python3 "$a" flow $v --out "$o" --base "$base" 2> "$o/err.txt"; rc=$?; e=$(date +%s.%N); curl -s "$base/__run/log" > "$o/log.json"
  r=$(python3 check.py --expected "$o/run.json" --log "$o/log.json" --answers "$o/answers.json" 2>/dev/null | python3 -c "import json,sys; d=json.load(sys.stdin); print(''.join('1' if d[t] else '0' for t in ['read','navigate','form','wait','dialog','screenshot','embed']), d['_notes']['screenshot'])" 2>/dev/null)
  printf '%s %s run %d rc=%d %.2fs %s %s\n' "$(basename "$a" .py)" "$v" "$i" "$rc" "$(echo "$e - $s" | bc)" "${r:-no-answers}" "$(head -c 220 "$o/err.txt")"
done
python3 "$a" sizes $v --out "$o" --base "$base" 2>&1 | tail -1
python3 "$a" stop $v --out "$o" --base "$base"
