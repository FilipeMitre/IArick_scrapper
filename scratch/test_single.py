import requests, urllib3, re
from bs4 import BeautifulSoup
urllib3.disable_warnings()

url = 'https://www.placidodecastro.ac.leg.br/@@search?SearchableText=295'
r = requests.get(url, timeout=10, verify=False)
soup = BeautifulSoup(r.text, 'html.parser')
res = soup.find(id='search-results') or soup.find(class_=re.compile(r'search-results|searchResults'))
if res:
    for a in res.find_all('a', href=True):
        print(a.get_text().strip(), "->", a['href'])
else:
    print("No results container found")
