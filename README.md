# HDD Scan

Desktopová aplikace pro Windows, která projde disk a ukáže, co na něm zabírá místo: složky a soubory od největších, barevně podle důležitosti. Disk **jen čte**, nic nemaže ani nemění.

## Spuštění

- **Bez Pythonu:** `dist\HddScan.exe` (sestaví ho `build.bat`).
- **Ze zdrojových kódů:** `start.bat` (při prvním spuštění vytvoří `.venv` a nainstaluje závislosti).

Vyberte vlevo disk, nebo tlačítkem *Vybrat složku…* jen jeho část. Mapa se ukáže hned po začátku skenování a průběžně roste, lze ji přitom i procházet. Úplné velikosti a ostatní záložky jsou k dispozici po dokončení.

Spuštění jako správce zpřístupní i část složek, které běžný uživatel číst nesmí.

## Co ukazuje

- **Mapa disku** – každá složka a soubor je blok, jehož plocha odpovídá velikosti a barva důležitosti. Velké složky ukazují uvnitř i svůj obsah. Kliknutím do složky vstoupíte, zpět vede cesta nad mapou nebo Backspace. Položky příliš malé na zobrazení spojuje šedý blok, kliknutím se rozbalí.
- **Co lze uvolnit** – celé složky, které lze obvykle smazat nebo stojí za kontrolu.
- **Největší soubory** – 500 největších souborů.
- Kliknutí na úroveň důležitosti vlevo zobrazí jen danou skupinu. Panel vpravo vysvětlí zařazení a ukáže položku v Průzkumníku.

| Úroveň | Význam |
|---|---|
| Systém | Windows. Nemazat. |
| Programy | Programy a jejich data. Odinstalovat, nemazat ručně. |
| Osobní data | Dokumenty, fotky, videa, projekty. Důležité. |
| Neurčeno | Aplikace nepozná účel. |
| Ke kontrole | Stažené soubory, instalátory, archivy, zálohy. |
| Postradatelné | Dočasné soubory, mezipaměti, koš, `node_modules`. |

Zařazení je **odhad podle umístění, názvu a přípony** (`classify.py`), obsah souborů se nečte. Před mazáním položku vždy zkontrolujte.

## Jak se počítá velikost

Počítá se skutečně obsazené místo: soubory OneDrive uložené jen v cloudu nezabírají nic a soubor s více názvy (pevné odkazy) se počítá jednou. Součet bývá menší než obsazené místo podle Windows, protože body obnovení a vnitřní data NTFS ve složkách vidět nejsou.

## Vývoj

| Soubor | Obsah |
|---|---|
| `classify.py` | pravidla důležitosti |
| `winfs.py` | čtení složek přes Windows API |
| `scanner.py` | průchod disku a dotazy na výsledek |
| `app.py` | endpointy `/api/*` (Flask) |
| `main.py` | okno (pywebview, bez síťového serveru) |
| `static/` | rozhraní |

```
.venv\Scripts\python -m unittest discover tests
.venv\Scripts\python tools\dev_server.py      rozhraní v prohlížeči (jen pro vývoj)
.venv\Scripts\python tools\make_icon.py       vygeneruje ikonu
```
