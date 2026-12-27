"""Compares the Codex solver's output with (a) the published OEIS terms and (b) this project's solvers.
Run from codex-check/:  py -3.11 compare.py
Three states per n: agrees, DISAGREES, not reached. First moves have no published source: agreement there is
agreement with this project's solvers only.  Writes COMPARISON.md and comparison.xlsx.
"""
import re, json, glob, sys
from pathlib import Path
H = Path(__file__).resolve().parent; CU = Path(sys.argv[1]) if len(sys.argv) > 1 else H.parent
LINE = re.compile(r"n=(\d+) value=(-?\d+) (?:best_)?first_moves=\[([0-9, ]*)\]")
def parse(path):
    out = {}
    for m in LINE.finditer(Path(path).read_text(encoding="utf-8", errors="replace")):
        out[int(m[1])] = (int(m[2]), tuple(int(x) for x in m[3].split(",") if x.strip()))
    return out
# published
seq = (H / "sources" / "A278587.seq").read_text()
off = int(re.search(r"%O A278587 (\d+)", seq)[1]); terms = [int(x) for x in re.search(r"%S A278587 (.*)", seq)[1].strip().rstrip(",").split(",")]
published = {off + i: v for i, v in enumerate(terms)}
# ours: every log this project keeps; all sources for an n must agree among themselves
ours = {}; conflict = set()
srcs = ["aws/expected_small.txt", "run_21_30.log", "layers_check_21_30.log", "layers_25_33.log", "layers_31_33.log", "layers_34.log", "layers_check_31_34.log", "layers_disk_27_34.log", "aws/results/disk_run/disk_39.log"]
srcs += [str(p.relative_to(CU)).replace("\\", "/") for p in sorted((CU / "aws" / "results").glob("main_*.log")) + sorted((CU / "aws" / "results").glob("check_*.log"))]
for s in srcs:
    p = CU / s
    if not p.exists(): continue
    for n, v in parse(p).items():
        ours.setdefault(n, {})[s] = v
ours_final = {}
for n, d in ours.items():
    if len(set(d.values())) == 1: ours_final[n] = (next(iter(d.values())), sorted(d))
    else: conflict.add(n)
# n >= 35: the rule used is that only an "AGREE n=N" line in aws/results/status.txt counts as this project's value
st = CU / "aws" / "results" / "status.txt"
agree_lines = {int(x) for x in re.findall(r"AGREE n=(\d+)", st.read_text(encoding="utf-8", errors="replace"))} if st.exists() else set()
def unconfirmed(n): return n >= 35 and n not in agree_lines
ONE = "agrees with our one solver for this n (two solvers in all)"
# codex: the Claude-run log for 3..20 and the runner log above that
codex = parse(H / "claude_run_3_20.log"); notreached = {}
for l in (H / "runner_log.jsonl").read_text().splitlines():
    r = json.loads(l)
    if r["status"] == "ok": codex.update(parse_line := {int(LINE.search(r["line"])[1]): (int(LINE.search(r["line"])[2]), tuple(int(x) for x in LINE.search(r["line"])[3].split(",") if x.strip()))})
    else: notreached[r["n"]] = r.get("reason", r["status"])
notreached = {n: why for n, why in notreached.items() if n not in codex}  # a later run may have finished it
rows = []
top = max(list(ours_final) + list(codex) + list(published))
for n in range(off, top + 1):
    c = codex.get(n); o = ours_final.get(n); pub = published.get(n)
    row = dict(n=n, published=pub, ours_value=o[0][0] if o else None, codex_value=c[0] if c else None)
    if c is None: row.update(vs_published="not reached" if pub is not None else "", vs_ours_value="not reached", vs_ours_first_moves="not reached", note=notreached.get(n, ""))
    else:
        row["vs_published"] = "" if pub is None else ("agrees" if c[0] == pub else "DISAGREES")
        row["vs_ours_value"] = "ours in conflict" if n in conflict else "no value of ours" if o is None else ("agrees" if c[0] == o[0][0] else "DISAGREES")
        row["vs_ours_first_moves"] = "ours in conflict" if n in conflict else "no value of ours" if o is None else ("agrees" if c[1] == o[0][1] else "DISAGREES")
        if unconfirmed(n) and o is not None and n not in conflict:
            for k, i in (("vs_ours_value", 0), ("vs_ours_first_moves", 1)):
                row[k] = ONE if c[i] == o[0][i] else "DISAGREES"
        fm = c[1]; row["codex_first_moves"] = "any" if fm == tuple(range(1, n + 1)) else ", ".join(map(str, fm)); row["note"] = ""
    row["our_sources"] = len(o[1]) if o else 0
    rows.append(row)
import pandas as pd
t = pd.DataFrame(rows)[["n", "published", "ours_value", "codex_value", "codex_first_moves", "vs_published", "vs_ours_value", "vs_ours_first_moves", "our_sources", "note"]]
with pd.ExcelWriter(H / "comparison.xlsx", engine="openpyxl") as x:
    t.to_excel(x, sheet_name="A278587 comparison", index=False); ws = x.sheets["A278587 comparison"]; ws.freeze_panes = "A2"; ws.auto_filter.ref = ws.dimensions
    for col in ws.columns: ws.column_dimensions[col[0].column_letter].width = min(50, max(10, max(len(str(c.value if c.value is not None else "")) for c in col) + 2))
reached = [r["n"] for r in rows if r["codex_value"] is not None]
dis = [r["n"] for r in rows if "DISAGREES" in (r["vs_published"], r["vs_ours_value"], r["vs_ours_first_moves"])]
X = 0
for r in rows:
    if r["codex_value"] is None or r["n"] in dis or r["vs_ours_value"] != "agrees": break
    X = r["n"]
summary = (f"Codex solver reached n = {min(reached)}..{max(reached)} with no gap: {reached == list(range(min(reached), max(reached) + 1))}.\n"
           f"Published terms (n = {off}..{off + len(terms) - 1}): {sum(r['vs_published'] == 'agrees' for r in rows)} agree, {sum(r['vs_published'] == 'DISAGREES' for r in rows)} disagree, {sum(r['vs_published'] == 'not reached' for r in rows)} not reached.\n"
           f"Against this project's values: {sum(r['vs_ours_value'] == 'agrees' for r in rows)} agree, {sum(r['vs_ours_value'] == 'DISAGREES' for r in rows)} disagree. First moves: {sum(r['vs_ours_first_moves'] == 'agrees' for r in rows)} agree, {sum(r['vs_ours_first_moves'] == 'DISAGREES' for r in rows)} disagree.\n"
           f"Not reached: {[r['n'] for r in rows if r['codex_value'] is None]} {notreached}.\nDisagreements: {dis or 'none'}.  Our logs in conflict with each other: {sorted(conflict) or 'none'}.\n"
           f"One solver of ours only, so Codex plus ours is two solvers (no AGREE line in aws/results/status.txt): {[r['n'] for r in rows if r['vs_ours_value'] == ONE] or 'none'}.\n"
           f"Agreement from n = {off} with no break up to X = {X}.\n")
def cell(v): return "" if v is None or (isinstance(v, float) and v != v) else str(int(v)) if isinstance(v, float) else str(v)
md = "| " + " | ".join(t.columns) + " |\n|" + "---|" * len(t.columns) + "\n" + "\n".join("| " + " | ".join(cell(v) for v in r) + " |" for r in t.itertuples(index=False))
(H / "COMPARISON.md").write_text("# Codex solver against the published terms and this project's solvers\n\n" + summary.replace("\n", "  \n") + "\n" + md + "\n", newline="\n", encoding="utf-8")
print(summary); sys.exit(1 if dis or conflict else 0)
