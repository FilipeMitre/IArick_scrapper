import csv

path = r"c:\Users\Luiz\Downloads\Telegram Desktop\MANIFESTO_CTM_ATUALIZADO_EXTRAIDO.csv"
with open(path, "r", encoding="utf-8-sig") as f:
    reader = csv.DictReader(f, delimiter=";")
    for r in reader:
        if r.get("UF") == "AC":
            print(f"{r['Município']:22} | Status: {r['Status']:8} | Arts: {r['Artigos ISS Vigentes']:3} | Arquivo: {r['Arquivo Markdown'][-35:] if r['Arquivo Markdown'] else '---'}")

