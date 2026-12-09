import os
import re

def parse_md_stats(filepath: str):
    if not os.path.exists(filepath):
        return None
    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()
    
    if "leggicomunali.it" in content:
        return None
    
    # Titulo
    m_title = re.search(r'## 🏛️ Norma \d+:\s*(.*?)\n', content)
    title = m_title.group(1).strip() if m_title else ""
    if re.match(r'^(?:top of page|\d{1,4}\b|LEI ORGÂNICA)', title, re.I):
        return None
    
    # Arts
    arts = re.findall(r'\*\*Art(?:igo|\.)\s*([^\*:]+)', content)
    total_arts = len(arts)
    if total_arts == 0:
        return None
    
    # Link
    m_link = re.search(r'- \*\*Fonte Oficial / Origem:\*\*\s*\[.*?\]\((http.*?)\)', content)
    link = m_link.group(1).strip() if m_link else ""
    
    # Date
    m_date = re.search(r'- \*\*Data da Consulta:\*\*\s*(.*?)\n', content)
    data_str = m_date.group(1).strip() if m_date else ""
    
    return {
        "title": title,
        "articles": total_arts,
        "link": link,
        "date": data_str
    }

for f in sorted(os.listdir(r"output\AC")):
    if f.endswith(".md"):
        p = os.path.join(r"output\AC", f)
        st = parse_md_stats(p)
        print(f"{f:35}: {st}")

