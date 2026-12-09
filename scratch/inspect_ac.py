import os
import re
import csv

ac_dir = r"output\AC"
print("=== ARQUIVOS EM output/AC ===")
for f in sorted(os.listdir(ac_dir)):
    if f.endswith(".md"):
        path = os.path.join(ac_dir, f)
        size = os.path.getsize(path)
        with open(path, "r", encoding="utf-8", errors="ignore") as fp:
            content = fp.read()
        arts = re.findall(r'\*\*Art\.\s*([^:\*]+)', content)
        iss_mentions = len(re.findall(r'(?:ISSQN|ISS|Imposto sobre Servi[cç]os)', content, re.I))
        title = ""
        m = re.search(r'## 🏛️ Norma \d+:\s*(.*?)\n', content)
        if m:
            title = m.group(1).strip()
        print(f"{f:35} | {size:7} B | {len(arts):3} arts | {iss_mentions:3} ISS mentions | {title[:35]}")

