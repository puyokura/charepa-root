#!/usr/bin/env bash
# Simulate the CI assertions against the checked-out tree.
set -eu
cd "$(dirname "$0")/.."

echo "== tools =="
rm -rf build
make -C . tools >/dev/null 2>&1
count=0
for f in build/*; do
  file "$f" | grep -q 'ARM aarch64' || { echo "$f is not aarch64"; exit 1; }
  file "$f" | grep -q 'statically linked' || { echo "$f is not static"; exit 1; }
  count=$((count + 1))
done
echo "verified $count binaries"

echo "== module identity =="
test -f src/prebuilt/myroot.ko
sha256sum src/prebuilt/myroot.ko
strings -a src/prebuilt/myroot.ko | grep -q 'vermagic=3.10.33'
echo "vermagic ok"

echo "== hunter syntax =="
bash -n src/tools/hunt2.sh
echo "hunt2.sh parses"

echo "== source appendix hashes =="
python3 - <<'PY'
import hashlib, os, re, sys
doc = open("docs/charepa-root-source-code.md", encoding="utf-8").read()
rows = re.findall(r"^\| `([^`]+)` \| (\d+) \| (\d+) \| `([0-9a-f]{16})` \|$", doc, re.M)
if len(rows) != 19:
    print("expected 19 table rows, found", len(rows))
    sys.exit(1)
for path, size, lines, prefix in rows:
    data = open(path, "rb").read()
    real = (len(data), data.count(b"\n") + (0 if data.endswith(b"\n") else 1),
            hashlib.sha256(data).hexdigest()[:16])
    if real != (int(size), int(lines), prefix):
        print("mismatch", path, (size, lines, prefix), real)
        sys.exit(1)
print("verified", len(rows), "files")
PY

echo "== document fences =="
for f in docs/*.md README.md; do
  n=$(grep -c '^```' "$f" || true)
  if [ $((n % 2)) -ne 0 ]; then echo "$f has an unclosed fence ($n)"; exit 1; fi
  echo "$f: $n fences"
done

echo "== no host identifiers =="
files=$(git ls-files | grep -v '\.ko$' | grep -v '^scripts/verify\.sh$')
if echo "$files" | xargs grep -l -E 'C:\\Users|/home/|192\.168\.' 2>/dev/null | grep -q .; then
  echo "host path leak"; exit 1
fi
python3 - <<'PY'
import re, subprocess, sys
bad = []
files = subprocess.run(["git", "ls-files"], capture_output=True, text=True).stdout.splitlines()
for path in files:
    if path.endswith(".ko"):
        continue
    text = open(path, "rb").read().decode("utf-8", "ignore")
    for m in re.finditer(r"(?:ro\.serialno\s+|androidboot\.serialno=)(\S+)", text):
        if m.group(1) != "ADB-SERIAL":
            bad.append((path, m.group(0)))
if bad:
    print("serial leak:", bad[:3])
    sys.exit(1)
print("serial redaction ok")
PY
echo "clean"
