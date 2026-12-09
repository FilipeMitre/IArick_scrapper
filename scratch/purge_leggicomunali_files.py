import os
import shutil

src_dir = "output"
archive_dir = os.path.join(src_dir, "_arquivados_leggicomunali")
os.makedirs(archive_dir, exist_ok=True)

to_move = []
for root, dirs, files in os.walk(src_dir):
    if "_arquivados_leggicomunali" in root:
        continue
    for f in files:
        if f.endswith(".md"):
            p = os.path.join(root, f)
            try:
                with open(p, "r", encoding="utf-8", errors="ignore") as fp:
                    content = fp.read()
                if "leggicomunali.it" in content:
                    to_move.append(p)
            except Exception as e:
                print("Read error:", p, e)

print(f"Total a mover: {len(to_move)}")
moved = 0
for p in to_move:
    rel = os.path.relpath(p, src_dir)
    dest = os.path.join(archive_dir, rel)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    try:
        shutil.move(p, dest)
        moved += 1
    except Exception as e:
        print("Move error:", p, e)

print(f"Total movidos: {moved}")
