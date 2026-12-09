import os
import shutil

archive_dir = r"output\_arquivados_leggicomunali"
output_dir = "output"

restored = 0
for root, dirs, files in os.walk(archive_dir):
    for f in files:
        if f.endswith(".md"):
            src_path = os.path.join(root, f)
            rel = os.path.relpath(src_path, archive_dir)
            dest_path = os.path.join(output_dir, rel)
            
            # Se o arquivo não existir no output, restaura!
            if not os.path.exists(dest_path):
                os.makedirs(os.path.dirname(dest_path), exist_ok=True)
                shutil.move(src_path, dest_path)
                restored += 1

print(f"Arquivos restaurados para output: {restored}")

# Remove a pasta de arquivo se estiver vazia
try:
    shutil.rmtree(archive_dir)
    print("Pasta _arquivados_leggicomunali removida.")
except Exception as e:
    print("Aviso ao remover pasta:", e)

