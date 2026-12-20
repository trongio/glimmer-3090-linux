#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Bench a local llama-server: decode speed, long-prompt prefill + needle, and coding tasks run
against hidden tests.  Usage: llm-bench.py PORT LABEL [--skip-long] [--rescore] [--effort=low|medium|high|xhigh]
Model-written top-level assert/print lines are dropped; only the hidden tests count.
Writes results to ~/.local/state/llm-bench/<LABEL>.json (full answers included)."""
import json, re, sys, time, subprocess, tempfile, pathlib, urllib.request

PORT, LABEL = sys.argv[1], sys.argv[2]
SKIP_LONG = "--skip-long" in sys.argv
EFFORT = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--effort=")), None)  # Glimmer: low|medium|high|xhigh
CODE_MAX = int(next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--code-max=")), 8192))
URL = f"http://127.0.0.1:{PORT}/v1/chat/completions"
OUT = pathlib.Path.home() / ".local/state/llm-bench"; OUT.mkdir(parents=True, exist_ok=True)


def ask(prompt, max_tokens, temperature=0.0):
    body = json.dumps({"messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens,
                       "temperature": temperature, "cache_prompt": False,
                       **({"chat_template_kwargs": {"reasoning_effort": EFFORT}} if EFFORT else {})}).encode()
    t = time.time()
    r = json.load(urllib.request.urlopen(urllib.request.Request(URL, body, {"Content-Type": "application/json"}), timeout=1800))
    m = r["choices"][0]["message"]; tm = r.get("timings", {})
    return {"wall_s": round(time.time() - t, 1), "content": m.get("content") or "",
            "reasoning_chars": len(m.get("reasoning_content") or ""), "finish": r["choices"][0]["finish_reason"],
            "prompt_n": tm.get("prompt_n"), "prefill_tps": round(tm.get("prompt_per_second", 0), 1),
            "gen_n": tm.get("predicted_n"), "decode_tps": round(tm.get("predicted_per_second", 0), 1)}


SPEED = [
    "Write a detailed explanation of how TCP congestion control works (slow start, AIMD, fast retransmit, CUBIC, BBR). Be thorough.",
    "Write a complete Laravel 12 controller, form request and Pest feature test for a CRUD API of 'invoices' with line items. Code only.",
    "Write a 600-word short story about a lighthouse keeper who finds a radio that receives tomorrow's weather.",
]

CODE = [  # (name, prompt, test code appended to the extracted solution)
    ("roman", "Write a Python function roman_to_int(s: str) -> int that converts a Roman numeral to an integer. Reply with one ```python code block only.",
     "assert roman_to_int('MCMXCIV')==1994\nassert roman_to_int('LVIII')==58\nassert roman_to_int('IV')==4\nassert roman_to_int('MMMCMXCIX')==3999"),
    ("intervals", "Write a Python function merge_intervals(iv: list[list[int]]) -> list[list[int]] that merges overlapping (or touching) closed intervals and returns them sorted. Reply with one ```python code block only.",
     "assert merge_intervals([[1,3],[2,6],[8,10],[15,18]])==[[1,6],[8,10],[15,18]]\nassert merge_intervals([[1,4],[4,5]])==[[1,5]]\nassert merge_intervals([])==[]\nassert merge_intervals([[5,7],[1,2]])==[[1,2],[5,7]]"),
    ("lru", "Write a Python class LRUCache with __init__(self, capacity: int), get(self, key) -> int (returns -1 if missing) and put(self, key, value), all O(1). Reply with one ```python code block only.",
     "c=LRUCache(2);c.put(1,1);c.put(2,2);assert c.get(1)==1;c.put(3,3);assert c.get(2)==-1;c.put(4,4);assert c.get(1)==-1;assert c.get(3)==3;assert c.get(4)==4"),
    ("dijkstra", "Write a Python function shortest_path(n: int, edges: list[tuple[int,int,int]], src: int, dst: int) -> int returning the shortest distance in a directed weighted graph (non-negative weights), or -1 if unreachable. Reply with one ```python code block only.",
     "assert shortest_path(4,[(0,1,1),(1,2,2),(0,2,5),(2,3,1)],0,3)==4\nassert shortest_path(3,[(0,1,1)],0,2)==-1\nassert shortest_path(1,[],0,0)==0"),
    ("tokenize", "Write a Python function eval_expr(s: str) -> float that evaluates an arithmetic expression with + - * / unary minus and parentheses, respecting precedence, without using eval/exec/ast. Reply with one ```python code block only.",
     "assert abs(eval_expr('2+3*4')-14)<1e-9\nassert abs(eval_expr('(2+3)*4')-20)<1e-9\nassert abs(eval_expr('-(3-5)*2/4')-1)<1e-9\nassert abs(eval_expr('10/4-1')-1.5)<1e-9\nassert abs(eval_expr('2*-3')+6)<1e-9"),
    ("regex", "Write a Python function is_match(s: str, p: str) -> bool implementing full-string regex matching where '.' matches any single character and '*' matches zero or more of the preceding element. Do not use the re module. Reply with one ```python code block only.",
     "assert not is_match('aa','a')\nassert is_match('aa','a*')\nassert is_match('ab','.*')\nassert is_match('aab','c*a*b')\nassert not is_match('mississippi','mis*is*p*.')\nassert is_match('','a*b*')\nassert not is_match('ab','.*c')"),
    ("sudoku", "Write a Python function solve_sudoku(board: list[list[int]]) -> list[list[int]] that returns the solved 9x9 board (0 = empty). It must solve hard puzzles in under 5 seconds. Reply with one ```python code block only.",
     "import copy\nb=[[8,0,0,0,0,0,0,0,0],[0,0,3,6,0,0,0,0,0],[0,7,0,0,9,0,2,0,0],[0,5,0,0,0,7,0,0,0],[0,0,0,0,4,5,7,0,0],[0,0,0,1,0,0,0,3,0],[0,0,1,0,0,0,0,6,8],[0,0,8,5,0,0,0,1,0],[0,9,0,0,0,0,4,0,0]]\n"
     "r=solve_sudoku(copy.deepcopy(b))\nassert all(sorted(row)==list(range(1,10)) for row in r)\nassert all(sorted(r[i][j] for i in range(9))==list(range(1,10)) for j in range(9))\n"
     "assert all(sorted(r[3*bi+i][3*bj+j] for i in range(3) for j in range(3))==list(range(1,10)) for bi in range(3) for bj in range(3))\nassert all(b[i][j] in (0,r[i][j]) for i in range(9) for j in range(9))"),
    ("palsubseq", "Write a Python function count_palindromic_subsequences(s: str) -> int that returns the number of DISTINCT non-empty palindromic subsequences of s (s has only letters a-d, length up to 1000), modulo 10**9+7. Reply with one ```python code block only.",
     "assert count_palindromic_subsequences('bccb')==6\nassert count_palindromic_subsequences('abcdabcdabcdabcdabcdabcdabcdabcddcbadcbadcbadcbadcbadcbadcbadcba')==104860361\nassert count_palindromic_subsequences('a')==1\nassert count_palindromic_subsequences('aaa')==3"),
]


def run_code(answer, test):
    blocks = re.findall(r"```(?:python)?\n(.*?)```", answer, re.S)
    if not blocks: return False, "no code block"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        code = re.split(r"\nif __name__\s*==", "\n" + blocks[-1])[0]
        code = "\n".join(l for l in code.splitlines() if not re.match(r"(assert |print\()", l))
        f.write(code + "\n\n" + test + "\n")
    p = subprocess.run([sys.executable, "-I", f.name], capture_output=True, text=True, timeout=20)
    return p.returncode == 0, p.stderr.strip()[-300:]


if "--rescore" in sys.argv:  # re-run the hidden tests on saved answers
    res = json.loads((OUT / f"{LABEL}.json").read_text())
    for c in res["code"]:
        c["passed"], c["err"] = run_code(c["content"], next(t for n, _, t in CODE if n == c["name"]))
        print(c["name"], c["passed"], c["err"][-120:])
    res["summary"]["code_pass"] = sum(c["passed"] for c in res["code"])
    (OUT / f"{LABEL}.json").write_text(json.dumps(res, indent=1)); sys.exit()

res = {"label": LABEL, "speed": [], "code": [], "long": None}
ask("Say hi.", 8)  # warm-up
for p in SPEED:
    r = ask(p, 600); res["speed"].append(r)
    print(f"speed  decode {r['decode_tps']:6.1f} tok/s  gen {r['gen_n']}  finish {r['finish']}", flush=True)

for name, p, test in CODE:
    r = ask(p, CODE_MAX); ok, err = run_code(r["content"], test)
    r.update(name=name, passed=ok, err=err); res["code"].append(r)
    print(f"code   {name:10s} {'PASS' if ok else 'FAIL'}  {r['gen_n']} tok  {r['wall_s']} s  {err[:80] if not ok else ''}", flush=True)

if not SKIP_LONG:
    text = pathlib.Path("/usr/share/common-licenses/GPL-3").read_text()
    hay = (text + "\n") * 5
    mid = len(hay) // 2
    hay = hay[:mid] + "\nNote from the archivist: the vault code is 7319-KESTREL.\n" + hay[mid:]
    r = ask(hay + "\n\nWhat is the vault code mentioned by the archivist? Answer with the code only.", 2048)
    r["needle_found"] = "7319-KESTREL" in r["content"]; r["content"] = r["content"][:200]; res["long"] = r
    print(f"long   prompt {r['prompt_n']} tok  prefill {r['prefill_tps']} tok/s  decode {r['decode_tps']}  needle {r['needle_found']}", flush=True)

d = [s["decode_tps"] for s in res["speed"]]
res["summary"] = {"decode_avg": round(sum(d) / len(d), 1), "code_pass": sum(c["passed"] for c in res["code"]),
                  "code_total": len(CODE), "code_tokens": sum(c["gen_n"] or 0 for c in res["code"]),
                  "code_wall_s": round(sum(c["wall_s"] for c in res["code"]), 1)}
print("SUMMARY", json.dumps(res["summary"]))
(OUT / f"{LABEL}.json").write_text(json.dumps(res, indent=1))
