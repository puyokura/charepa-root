#!/usr/bin/env python3
"""Repository consistency checks run by scripts/verify.sh and CI."""
import hashlib
import os
import re
import subprocess
import sys
import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
errors = []


def err(msg):
    errors.append(msg)
    print("ERROR:", msg)


def file_stats(path):
    data = open(path, "rb").read()
    text = data.decode("utf-8", "ignore")
    lines = data.count(b"\n") + (0 if data.endswith(b"\n") else 1)
    return text, len(data), lines, hashlib.sha256(data).hexdigest()


def read(path):
    return open(path, encoding="utf-8").read()


SOURCE_FILES = [
    "src/tools/k178.c", "src/tools/hunt2.sh", "src/tools/k138.c",
    "src/tools/k126.c", "src/tools/k145.c", "src/tools/k169.c",
    "src/tools/k37.c", "src/tools/k42.c", "src/module/myroot.c",
    "src/module/Makefile", "src/tools/rw3.c", "src/tools/hook5.c",
    "src/tools/install_hook.c", "src/tools/recov.c", "src/tools/modload.c",
    "src/tools/chk.c", "src/tools/lsx.c", "src/tools/gtest.c",
    "src/tools/broot3.c",
]


def check_source_appendix():
    doc = read("docs/charepa-root-source-code.md")
    rows = re.findall(
        r"^\| `([^`]+)` \| (\d+) \| (\d+) \| `([0-9a-f]{16})` \|$", doc, re.M
    )
    if len(rows) != len(SOURCE_FILES):
        err(f"source appendix: expected {len(SOURCE_FILES)} table rows, found {len(rows)}")
    seen = []
    for path, size, lines, sha16 in rows:
        seen.append(path)
        if path not in SOURCE_FILES:
            err(f"source appendix: unexpected table path {path}")
            continue
        try:
            text, real_size, real_lines, real_sha = file_stats(path)
        except OSError as exc:
            err(f"source appendix: cannot read {path}: {exc}")
            continue
        if (int(size), int(lines), sha16) != (real_size, real_lines, real_sha[:16]):
            err(f"source appendix table mismatch for {path}")
        head = "### `" + path + "`"
        start = doc.find(head)
        if start < 0:
            err(f"source appendix: missing section for {path}")
            continue
        fence = doc.find("```", start)
        open_end = doc.find("\n", fence)
        close = doc.find("\n```", open_end)
        if fence < 0 or open_end < 0 or close < 0:
            err(f"source appendix: malformed code block for {path}")
            continue
        body = doc[open_end + 1:close]
        if body.encode("utf-8") != open(path, "rb").read():
            err(f"source appendix embedded body differs from {path}")
        bm = re.search(
            r"（(\d+) バイト / (\d+) 行 / SHA-256 `([0-9a-f]{64})`）",
            doc[fence:],
        )
        if not bm:
            err(f"source appendix: missing measurement line for {path}")
        elif (int(bm.group(1)), int(bm.group(2)), bm.group(3)) != (
            real_size, real_lines, real_sha
        ):
            err(f"source appendix measurement line mismatch for {path}")
    if seen != SOURCE_FILES:
        err("source appendix: table row order differs from canonical list")
    sections = re.findall(r"^### `(src/[^`]+)`$", doc, re.M)
    if sorted(sections) != sorted(SOURCE_FILES) or len(sections) != len(SOURCE_FILES):
        err(f"source appendix: expected {len(SOURCE_FILES)} source sections, found {len(sections)}")
    print(f"source appendix: {len(rows)} table rows, bodies, and full hashes match")


def check_docs_metadata():
    docs_readme = read("docs/README.md")
    story_text, story_bytes, story_lines, _ = file_stats("docs/charepa-root-full-story.md")
    chapters = len(re.findall(r"^## ", story_text, re.M))
    for name in ["charepa-root-full-story.md", "charepa-root-source-code.md", "br2-compatibility.md"]:
        _, size, lines, _ = file_stats("docs/" + name)
        m = re.search(
            r"^\| `" + re.escape(name) + r"` \| ([\d,]+) \| ([\d,]+) \| (.*) \|$",
            docs_readme,
            re.M,
        )
        if not m:
            err(f"docs/README.md: missing size row for {name}")
            continue
        if (int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))) != (lines, size):
            err(f"docs/README.md: size row mismatch for {name}")
        if name == "charepa-root-full-story.md":
            if m.group(3).strip() != f"全過程記録。{chapters} 章":
                err("docs/README.md: full-story chapter label mismatch")
        if name == "charepa-root-source-code.md":
            if f"（{len(SOURCE_FILES)} ファイル、SHA-256 付き）" not in m.group(3):
                err("docs/README.md: source file count label mismatch")

    readme = read("README.md")
    m = re.search(r"docs/charepa-root-full-story\.md\s+全過程記録（(\d+) 章、([\d,]+) 行）", readme)
    if not m:
        err("README.md: missing full-story inventory line")
    elif (int(m.group(1)), int(m.group(2).replace(",", ""))) != (chapters, story_lines):
        err("README.md: full-story chapter or line count mismatch")

    c_files = [f for f in os.listdir("src/tools") if f.endswith(".c")]
    total_files = [f for f in os.listdir("src/tools") if f.endswith(".c") or f == "hunt2.sh"]
    makefile = read("Makefile")
    mt = re.search(r"^TOOL_NAMES := (.+)$", makefile, re.M)
    tool_bins = len(mt.group(1).split()) if mt else -1
    m = re.search(r"^src/tools/\s+(.+)$", readme, re.M)
    if not m:
        err("README.md: missing src/tools inventory line")
    else:
        desc = m.group(1)
        for needle in [
            f"C ソース {len(c_files)} 本",
            f"計 {len(total_files)} ファイル",
            f"ビルド成果物 {tool_bins} 本",
        ]:
            if needle not in desc:
                err(f"README.md: src/tools count missing '{needle}'")
    _, ko_size, _, _ = file_stats("src/prebuilt/myroot.ko")
    m = re.search(r"src/prebuilt/myroot\.ko\s+実際に動かしたモジュール（([\d,]+) バイト）", readme)
    if not m or int(m.group(1).replace(",", "")) != ko_size:
        err("README.md: prebuilt myroot.ko size mismatch")
    print(f"docs metadata: {chapters} chapters, {story_lines} story lines, source sizes match")


def parse_turn_ranges(text):
    turns = []
    for a, b in re.findall(r"T(\d+)(?:–T?(\d+))?", text):
        lo = int(a)
        hi = int(b) if b else lo
        turns.extend(range(lo, hi + 1))
    return turns


def check_story_structure():
    story = read("docs/charepa-root-full-story.md")
    sec21 = re.search(r"### 2\.1 局面の一覧\n(.*?)\n### 2\.2", story, re.S)
    if not sec21:
        err("full-story: missing 2.1 table")
        return
    mapping = {}
    table_ranges = {}
    for line in sec21.group(1).splitlines():
        m = re.match(r"^\| (\d+)(?:–\d+)?\. [^|]*\(([^)]*T[^)]*)\)", line)
        if not m:
            continue
        ch = int(m.group(1))
        turns = parse_turn_ranges(m.group(2))
        table_ranges[ch] = set(turns)
        for t in turns:
            if t in mapping:
                err(f"full-story 2.1: turn T{t} appears in chapters {mapping[t]} and {ch}")
            mapping[t] = ch
    if set(mapping) != set(range(1, 123)):
        missing = sorted(set(range(1, 123)) - set(mapping))
        err(f"full-story 2.1: turns not covered exactly once: {missing[:10]}")
    rows = re.findall(r"^\| (\d+) \| [^|]+ \| (\d+) \| [^|]*\|[^|]*\|$", story, re.M)
    if len(rows) != 122:
        err(f"full-story 2.2: expected 122 turn rows, found {len(rows)}")
    if [int(t) for t, _ in rows] != list(range(1, 123)):
        err("full-story 2.2: turn numbers are not contiguous 1..122")
    prev_time = None
    for t, ts, ch in re.findall(r"^\| (\d+) \| (\d\d-\d\d \d\d:\d\d) \| (\d+) \|", story, re.M):
        tm = datetime.datetime.strptime("2026-" + ts, "%Y-%m-%d %H:%M")
        if prev_time is not None and tm < prev_time:
            err(f"full-story 2.2: timestamp goes backwards at T{t}")
        prev_time = tm
    for t, ch in rows:
        t, ch = int(t), int(ch)
        if mapping.get(t) != ch:
            err(f"full-story 2.2: T{t} chapter {ch} != 2.1 chapter {mapping.get(t)}")
    for m in re.finditer(r"^## (\d+)\. [^\n]*（([^、）]+)、", story, re.M):
        ch = int(m.group(1))
        if ch not in table_ranges:
            continue
        heading_set = set(parse_turn_ranges(m.group(2)))
        if heading_set != table_ranges[ch]:
            err(f"full-story chapter {ch} heading turns differ from 2.1 table")
    docs_readme = read("docs/README.md")
    for m in re.finditer(r"^\| (\d+) \| [^\n]*（([^）]*T[^）]*)）", docs_readme, re.M):
        ch = int(m.group(1))
        if ch in table_ranges and set(parse_turn_ranges(m.group(2))) != table_ranges[ch]:
            err(f"docs/README.md chapter {ch} turns differ from full-story 2.1 table")
    print(f"story structure: 122 turns, {len(table_ranges)} turn-bearing chapters match")


def check_redaction():
    tracked = subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True, check=True
    ).stdout.splitlines()
    skip = {"scripts/check_repo.py", "scripts/verify.sh"}
    host_re = re.compile(r"C:\\Users|/home/|192\.168\.")
    serial_ctx = re.compile(r"(?:ro\.serialno\s+|androidboot\.serialno[= ])(\S+)")
    serial_raw = re.compile(r"(?<![A-Za-z0-9])[0-9][A-Z0-9][0-9][A-Z][0-9]{6}(?![A-Za-z0-9])")
    for path in tracked:
        if path.endswith(".ko") or path in skip:
            continue
        text = open(path, "rb").read().decode("utf-8", "ignore")
        if host_re.search(text):
            err(f"redaction: host identifier in {path}")
        for m in serial_ctx.finditer(text):
            if m.group(1).strip("`.,;:") != "ADB-SERIAL":
                err(f"redaction: serial context in {path}: {m.group(0)}")
        for m in serial_raw.finditer(text):
            err(f"redaction: raw serial-like token in {path}: {m.group(0)}")
    print("redaction: no host identifier or raw serial in tracked files")


if __name__ == "__main__":
    check_source_appendix()
    check_docs_metadata()
    check_story_structure()
    check_redaction()
    if errors:
        print(f"{len(errors)} check(s) failed")
        sys.exit(1)
    print("all repository checks passed")
