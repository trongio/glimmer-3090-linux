#!/usr/bin/env python3
"""Deep-context needle test: llm-needle.py PORT COPIES [EFFORT]. One GPL-3 copy is ~7.5K tokens."""
import json, sys, time, urllib.request
port, copies = sys.argv[1], int(sys.argv[2]); effort = sys.argv[3] if len(sys.argv) > 3 else None
text = open("/usr/share/common-licenses/GPL-3").read()
parts = [text] * copies
parts.insert(copies // 4, "\nNote from the archivist: the vault code is 7319-KESTREL.\n")
parts.insert(3 * copies // 4, "\nSecond note: the courier's name is Odalys Brennan.\n")
q = "\n\nAnswer both: what is the vault code, and what is the courier's name? Reply in one line."
body = {"messages": [{"role": "user", "content": "".join(parts) + q}], "max_tokens": 1024, "temperature": 0}
if effort: body["chat_template_kwargs"] = {"reasoning_effort": effort}
t = time.time()
r = json.load(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=7200))
tm, c = r["timings"], r["choices"][0]["message"].get("content") or ""
print(f"prompt {tm['prompt_n']} tok, prefill {tm['prompt_per_second']:.0f} tok/s, decode {tm['predicted_per_second']:.1f} tok/s, wall {time.time()-t:.0f}s")
print("code:", "7319-KESTREL" in c, "| name:", "Odalys Brennan" in c, "|", c.strip()[:160])
