# HDD Scan

Desktopová aplikace pro macOS a Windows. Ukáže, co zabírá místo na disku, a seřadí složky a soubory podle velikosti. Barvy označují jejich důležitost. Skener **jen čte metadata**, nic nemaže ani nemění.

## macOS

Hotovou aplikaci `dist/HDD Scan.app` otevřete dvojklikem ve Finderu. Můžete ji také přetáhnout do složky Aplikace. Obsahuje vlastní Python a používá systémový WebKit. Desktopová verze nespouští síťový server.

Pro spuštění ze zdrojových kódů potřebujete Python 3.12 nebo novější. Otevřete `start.command` nebo v Terminálu ve složce projektu spusťte `./start.command`. Při prvním spuštění se vytvoří `.venv` a stáhnou se závislosti.

Samostatnou aplikaci sestavíte na Macu příkazem

```sh
./start.command --build
```

Balíček se sestaví pro architekturu použitého Pythonu. Je podepsaný lokálně (ad hoc) a nemá notarizaci od Applu. Při přenosu na jiný Mac může systém spuštění omezit.

macOS se může při skenování zeptat na přístup k chráněným složkám. Nepřístupné složky skener přeskočí. Pro širší přístup můžete aplikaci povolit **Nastavení systému → Soukromí a zabezpečení → Úplný přístup k disku** a spustit ji znovu. Při spuštění ze zdrojů se oprávnění mohou týkat Terminálu.

## Windows

- **Bez Pythonu:** `dist\HddScan.exe` (sestaví ho `build.bat`).
- **Ze zdrojových kódů:** `start.bat` (při prvním spuštění vytvoří `.venv` a nainstaluje závislosti).

Spuštění jako správce zpřístupní i část složek, které běžný uživatel číst nesmí.

## Co ukazuje

Vyberte vlevo disk, nebo tlačítkem *Vybrat složku…* jen jeho část. Mapa se ukáže hned po začátku skenování a průběžně roste, lze ji přitom i procházet. Úplné velikosti a ostatní záložky jsou k dispozici po dokončení.

- **Mapa disku** – každá složka a soubor je blok, jehož plocha odpovídá velikosti a barva důležitosti. Velké složky ukazují uvnitř i svůj obsah. Kliknutím do složky vstoupíte, zpět vede cesta nad mapou nebo Backspace. Položky příliš malé na zobrazení spojuje šedý blok, kliknutím se rozbalí.
- **Co lze uvolnit** – celé složky, které lze obvykle smazat nebo stojí za kontrolu.
- **Největší soubory** – 500 největších souborů.
- Kliknutí na úroveň důležitosti vlevo zobrazí jen danou skupinu. Panel vpravo vysvětlí zařazení a umožní vybrat položku ve Finderu nebo Průzkumníku.

| Úroveň | Význam |
|---|---|
| Systém | Součásti macOS nebo Windows. Nemazat. |
| Programy | Programy a jejich data. Odinstalovat, nemazat ručně. |
| Osobní data | Dokumenty, fotky, videa, projekty. Důležité. |
| Neurčeno | Aplikace nepozná účel. |
| Ke kontrole | Stažené soubory, instalátory, archivy, zálohy. |
| Postradatelné | Dočasné soubory, mezipaměti, koš, `node_modules`. |

Zařazení je **odhad podle umístění, názvu a přípony** (`classify.py`), obsah souborů se nečte. Před mazáním položku vždy zkontrolujte.

## Jak se počítá velikost

Do celkového součtu se soubor s více názvy (pevné odkazy) započítá jednou.

**macOS** počítá přidělené bloky souborů (`st_blocks × 512`). Skener nenásleduje symbolické odkazy ani nepřechází na další svazky. Připojené místní disky se skenují samostatně. Při průchodu startovacího disku vynechává `/System/Volumes`, protože uživatelská data jsou už přístupná přes běžné cesty. Snímky APFS, klony se sdílenými bloky a nepřístupné složky mohou způsobit rozdíl proti údajům Finderu. Velikost položky proto nemusí odpovídat místu, které se uvolní jejím smazáním.

**Windows** používá údaje o přiděleném místě z Windows API. Soubory OneDrive uložené jen v cloudu nezabírají nic. Součet bývá menší než obsazené místo podle Windows, protože body obnovení a vnitřní data NTFS ve složkách vidět nejsou.

## Vývoj

| Soubor | Obsah |
|---|---|
| `classify.py` | pravidla důležitosti |
| `filesystem.py` | výběr rozhraní podle platformy |
| `macfs.py` | svazky macOS a čtení metadat souborů |
| `winfs.py` | čtení složek přes Windows API |
| `scanner.py` | průchod disku a dotazy na výsledek |
| `app.py` | endpointy `/api/*` (Flask) |
| `main.py` | okno (pywebview, bez síťového serveru) |
| `static/` | rozhraní |

Na macOS

```sh
.venv/bin/python -m unittest discover tests
.venv/bin/python tools/dev_server.py
```

Na Windows

```
.venv\Scripts\python -m unittest discover tests
.venv\Scripts\python tools\dev_server.py      rozhraní v prohlížeči (jen pro vývoj)
.venv\Scripts\python tools\make_icon.py       vygeneruje ikonu
```
