# Habanos-Wächter: Leitfaden für Claude

Dieses Projekt überwacht deutsche Online-Shops auf kubanische Zigarren (Habanos) und schickt
Push-Nachrichten (ntfy, iPhone), wenn etwas **wieder verfügbar** oder **neu** ist. Es läuft
vollständig auf GitHub Actions in diesem öffentlichen Repo. Der Nutzer spricht Deutsch und ist
kein Entwickler: Antworten auf Deutsch, Technik in einfachen Worten.

## Grundregeln

- **Vor jedem Push `git pull --rebase origin main`.** Der Bot committet bei jedem Lauf
  („Bestand aktualisiert“), also mehrmals pro Stunde.
- **Tests vor jedem Commit:** `python -m pytest -q` (alle müssen grün sein). Für jeden neuen
  Parser gibt es eine gekürzte HTML/JSON-Probe unter `tests/fixtures/` und einen Test.
- **Keine Geheimnisse ins Repo oder in den Chat:** ntfy-Thema und Tokens liegen in GitHub-Secrets
  bzw. bei cron-job.org. Der Nutzer soll Tokens nie in den Chat kopieren.
- **Bot-Schutz nicht umgehen** (Cloudflare usw.). Ein Shop, der blockt, wird ausgelassen.
- **Keine Herkunftsangaben in `historie.csv`** oder sonst im Repo darüber, woher die
  historischen Fundmeldungen stammen; keine Personennamen oder Nachrichtentexte speichern.
- Shops schonend abfragen (`PAUSE_BETWEEN_PAGES = 1.5` s, eigener User-Agent). Neue Shops bekommen
  `BOT_USER_AGENT` (ehrliche Kennung). Die alten laufen noch mit `USER_AGENT`, das sich als Chrome
  ausgibt; das bleibt vorerst so (Entscheidung vom 23.12.2026). Vor dem Einbau robots.txt prüfen.
- Die Arbeitsumgebung von Claude erreicht die Shops oft nicht direkt (Proxy). Shop-Seiten
  untersucht man dann im Browser-Fenster der Claude-App; geprüft wird live über einen
  Workflow-Lauf (siehe „Lauf auslösen“).

## Dateien

| Datei | Inhalt |
|---|---|
| `waechter.py` | Hauptprogramm: Parser und Abrufe je Shop, Vergleich mit dem letzten Stand, Push |
| `state.json` | letzter Bestand je Shop (vom Bot gepflegt, nicht von Hand ändern ohne Grund) |
| `verlauf.csv` | jedes Ereignis mit Zeit (`;`-getrennt): `zeit_utc;zeit_berlin;wochentag;stunde;shop;ereignis;artikel;packung;preis;verfuegbar_stunden;url;schluessel` |
| `auswertung.py` → `auswertung.md` | Musterauswertung (Wochentage, Tageszeiten, Wareneingänge, Prognose, Haltbarkeit, Neuheiten); läuft nach jedem Lauf |
| `historie.csv` | 273 gesammelte historische Funde 2023–2026 (`zeit_utc;zeit_berlin;wochentag;stunde;shop;artikel`), fließen in die Zeitmuster ein |
| `neuheiten.py` → `neuheiten.csv` | wann Shops Produkte neu angelegt / wieder veröffentlicht haben (Zeitstempel der Shopsysteme) |
| `wunschliste.txt` | Wunsch-Zigarren mit höchster Priorität (61 Einträge) |
| `.github/workflows/waechter.yml` | der Workflow |
| `bot.json` | Steckbrief für die lokale **Bot-Zentrale** des Nutzers (eigene App außerhalb dieses Repos: `Desktop\05_Hyperfokus & Deepdive\Bot-Zentrale`, Ansicht `static/views/bestand.js`). Enthält Shopnamen (Test prüft Gleichstand mit `SHOPS`), Datendateien, Workflow-Knöpfe. Neuer Shop → auch hier eintragen. Der Wunschlisten-Abgleich der App ist ein JS-Nachbau von `wish_for()` – bei Regeländerungen dort mitziehen |
| `tests/` | pytest; `conftest.py` leitet `STATE_FILE`, `LOG_FILE`, `WISH_FILE` in ein Temp-Verzeichnis um |

## Die 39 Shops (`SHOPS` in waechter.py)

Modus `voll` = Seite zeigt auch Ausverkauftes; `nur_lieferbar` = Liste enthält nur Lieferbares
(fehlt etwas, gilt es als ausverkauft; Neues heißt dann „neu oder wieder da“);
`nur_neu` = kein Lagerstand sichtbar, nur Neuheiten. ⚡ = auch in der 5-Minuten-Nachprüfung.

| id | Name | System / Quelle | Modus |
|---|---|---|---|
| zigarrentraum | Zigarrentraum | WooCommerce Store API (Varianten je Packung) | voll |
| casabenden ⚡ | Casa Benden | eigene Seite, `?nur_lieferbar=1`, Blättern über `von=` | nur_lieferbar |
| brinkmann ⚡ | Brinkmann Finest | Kategorie Kuba (listet nur Kaufbares) | nur_lieferbar |
| noblego | Noblego | Magento | voll |
| zigarrede | zigarre.de | Magento, `?p=N` (`product_list_limit` untersagt die robots.txt) | voll |
| wolsdorff ⚡ | Wolsdorff | Shopware 6 (`is-out-of-stock`) | voll |
| tabacstore ⚡ | Tabacstore | Shopware 6, `?immediately-available=1` | nur_lieferbar |
| dalay ⚡ | Dalay Zigarren | JTL NOVA, ganze Kategorie (12 Seiten `_sN`), Etikett auf dem Bild zählt; Nachprüfung liest nur Seite 1 (`fetch_dalay`) | nur_lieferbar |
| peterheinrichs | Peter Heinrichs | Shopware 6, 29 Markenseiten unter `/zigarren/kuba/` (Adressen mit `?` untersagt die robots.txt) | voll |
| falkum | Tabakhaus Falkum | Magento | voll |
| ccigars ⚡ | c-cigars | Shopify `products.json` | voll |
| lagalana ⚡ | La Galana | Shopify | voll |
| dominique | Dominique London (ehem. Casa del Puro) | Odoo | nur_neu |
| starkezigarren ⚡ | StarkeZigarren | JTL NOVA (nur `#product-list`, Slider ignorieren) | nur_lieferbar |
| pipehouse | Pipe House | WooCommerce Store API, Kategorie-ID 10856, X-WP-Total fehlerhaft, Marke aus `brands` | voll |
| nobbis ⚡ | Nobbis Tabakwelt | WooCommerce Store API, Kategorie-ID 53 | voll |
| paulbugge | Paul Bugge | eigenes System, `?page=N`, Punkt `forestgreen` = lieferbar, `red` = nicht | voll |
| cigarrenversand24 | Cigarrenversand24 | OXID: „Habanos-Specialist“-Liste + handgepflegte Liste „Unsere VERFÜGBAREN Habanos“, zusammengeführt über `anid` | voll |
| herzog ⚡ | Zigarren Herzog | Shopify, Kollektion `kubanische-zigarren` (hieß bis 08.12.2026 `kuba`), Marke aus `vendor` voranstellen | voll |
| tabakfreund | Tabakfreund | WooCommerce Store API, Kategorie-ID 42 | voll |
| tabak24 | tabak24 (Tabaklounge Frankfurt) | Shopify; „lieferbar“ heißt hier bestellbar, der Shop ordert teils erst beim Importeur | voll |
| no7 | No.7 Augsburg | Shopify, Kollektion `kuba` | voll |
| humidorlandshut | Humidor Landshut | Shopify, Kollektion `kuba` | voll |
| zigarrensturm | Zigarren Sturm | WooCommerce Store API, Kategorie-ID 229954 | voll |
| tabakmeier | Tabak Meier | WooCommerce Store API, Kategorie-ID 45 | voll |
| menrath | Zigarrenhaus Menrath | WooCommerce Store API, Kategorie-ID 172 | voll |
| cigarrencontor | Cigarrencontor Chemnitz | WooCommerce Store API ohne Kategorie, Auswahl über `HABANOS_BRANDS`; listet nur Vorhandenes | nur_lieferbar |
| selectedcigars | Selected Cigars (LCDH Düsseldorf, Königsallee) | Magento, 17 Seiten zu 20 (größere Seiten: Zeitüberschreitung) | voll |
| lcdhstuttgart | Casa del Habano Stuttgart (= tabacum.de) | Magento, nur Seite 1 (`?p=` untersagt die robots.txt; Lieferbares steht vorn) | nur_lieferbar |
| zechbauer | Zechbauer München | Shopware 6, `delivery-soldout` | voll |
| tabakhaus24 | Tabakhaus24 | JTL NOVA mit Lagerstand im Kasten (`status-text`), Seiten `_sN` | voll |
| helgoland | Onlineshop Helgoland | Shopware 6, Knopf „Benachrichtigen“ = ausverkauft | voll |
| tabakbrucker | Tabak Brucker | eigenes System, nur „sofort versandbereit“ zählt, nur Herkunftsland Kuba | voll |
| lacasadetabaco | La Casa del Tabaco | Lightspeed, `?limit=100&format=json`, 2 s Pause laut robots.txt | voll |
| tabaktraeber | Tabak Träber | modified eCommerce, Herstellerseite „5th Avenue“ (26 Seiten `:.:1:N.html`), nur Kuba-Marken unter `/Zigarren/`; Lieferbares wird auf der Produktseite nachgeprüft (Liste irrt vereinzelt) | voll |
| rauchlounge | Rauch-Lounge (Heinsberg) | JTL mit eigenem Aufbau, Seiten `_sN`, Vermerk „ausverkauft“ | voll |
| humidorado | El Humidorado (Garmisch) | Gambio, Kategorie „Verfügbare kubanische Zigarren“; Etikett „NICHT VERFÜGBAR“ geht vor | nur_lieferbar |
| estacion | Estación Cigars (Groß-Gerau) | JTL NOVA, 28 Markenseiten `…-zigarren-kuba`, Etikett wie bei Dalay | voll |
| tabakwelt | Tabak Welt (Köln) | Shopware 6, Liste blendet Ausverkauftes aus | nur_lieferbar |

**Bewusst nicht dabei:** Zigarrenschachtel (Cloudflare blockt GitHub; Code auskommentiert),
Tabak-Kontor Leipzig (`tabakkontor`, seit 28.11.2026 HTTP 403 für GitHub, vom Laptop aus ladbar =
Sperre, nicht umgehen; in `SHOPS` auskommentiert, `fetch_tabakkontor` und Bestand in `state.json` bleiben),
habanos-zigarren.com (`habanoszigarren`, Shop geschlossen, Schnittstelle meldet trotzdem Ware; auskommentiert),
CIGARWORLD (gleiche Firma und gleiches Lager wie Casa Benden → doppelte Meldungen;
`fetch_cigarworld` existiert noch, ist nicht in `SHOPS`).

Neuen Shop hinzufügen: `parse_…` + `fetch_…` (oder vorhandene Fabriken wie
`make_shopify_fetcher`, `make_woo_fetcher`, `make_jtl_fetcher`), Eintrag in `SHOPS` und
`SHOP_URLS` (Klickziel der Nachricht), Fixture + Test, README-Liste. Welche Händler am 23.12.2026
schon geprüft und warum sie nicht eingebaut wurden, steht unter „Geprüfte Shops ohne Einbau“. Vorher prüfen, ob Havannas mit Lagerstand online stehen.

### Geprüfte Shops ohne Einbau (23.12.2026)

- **Gleiche Firma, gleiches Lager:** zigarrenwelt.de, rauchr.de und hacico.de (Tabac Benden = Casa Benden), cigarmaxx.de
  (Solid Taste = Noblego), la-casa-del-habano-koblenz.de (Pipe House), la-casa-del-habano.com
  (Peter Heinrichs), tabacum.de (= Casa del Habano Stuttgart).
- **Kein verlässlicher Lagerstand:** Pfeifen Huber (Liste „verfügbare“ passt nicht zu den Produktseiten),
  cigarrenversand.de (Weinig; Schnittstelle meldet alles als vorrätig, die Seite sagt „Nicht verfügbar“),
  tabakpfeife24, humidor-import, der-schnapsstodl.de, peakfein-shop.de.
- **Zu viele Seiten für zu wenig Ware:** tabakhaus-schneider.com (rund 50 Seiten), cigarre24.de (keine
  Kuba-Kategorie, nur Markenseiten); bei beiden war alles vergriffen.
- **Kaum Havannas:** tabak-boerse24.de (nur Guantanamera), shop-delicado-weinhandel.de (2 Artikel), tabak-nitz.de (leer).
- **Blockt:** lcdh-bonn.de (Schnittstelle HTTP 403), tabakguru.de (Cloudflare), tabak-vogt.de (robots.txt).
- **Keine Havannas online:** Veicht, Pfeifen Shop Online (zurzeit leer), Dürninger (Onlineshop
  eingestellt), Schneiderwind (Kategorie abgeschaltet), Cigarren Schum (Umbau), Duske & Duske (nicht erreichbar).
- **Sitz nicht in Deutschland:** zigarreshop.de (Wien), konradlifestyle.com (Schweiz).
- **Zurückgestellt:** zigarrenschmiede.com, thecigarsmoker.com, ludwig-tabakwaren.de.

## Ablauf eines Laufs

1. Jeder Shop wird gelesen → Liste von `Item(key, name, pack, price, url, available, group)`.
   Die Shops werden **gleichzeitig** gelesen (`PARALLEL_SHOPS = 8` Threads, je Shop eigene
   Sitzung über `fetch_shop()`; Pause zwischen Seiten bleibt je Shop). Gestartet wird in der
   Reihenfolge `shop_order()` (erst `FAST_SHOPS`). Ausgewertet und gemeldet wird jeder Shop im
   Hauptthread, sobald er fertig ist (Bestand nie aus Threads ändern). Voller Durchgang ~3,5 Min.
   (23.12.2026 vom Laptop gemessen; am längsten braucht Selected Cigars mit rund 3 Min.).
2. Filter `is_wanted()`: Zubehör (`ACCESSORY_WORDS`: Feuerzeug, Humidor, Etui, Jar, leer, Buch …,
   außer „mit N Zigarren“ / „5er Metalletui“ / „25er Jar“) und Nicht-Havannas
   (`NON_HABANOS`: VegaFina, Maria Mancini) fliegen bei allen Shops raus.
3. `plausible()` schützt vor halb geladenen Seiten (Vergleich mit `last_count`) und vor Umbauten, nach
   denen plötzlich alles lieferbar aussieht (`MAX_NEW_AVAILABLE`); Fehler ändern
   den Bestand nicht. Nach 6 Fehlläufen in Folge gibt es eine Warnung, dann eine Entwarnung.
   Dazwischen erinnert `failure_reminder()` ab dem Folgetag höchstens einmal täglich (ab 9 Uhr
   deutscher Zeit) gesammelt an alle ausgefallenen Shops (`failure_reminder_day` in `state.json`).
4. `compare()` erzeugt Ereignisse: `wieder_da`, `neu`, `neu_oder_wieder`, `neu_nicht_lieferbar`,
   `ausverkauft` (nur protokolliert, nie gepusht; mit `verfuegbar_stunden`).
   Der erste Lauf eines Shops ist nur Ausgangsbestand.
5. `log_events()` → `verlauf.csv`; `notify()` → **eine Nachricht pro Shop** (`shop_message()`):
   alle Zigarren mit Packungen und Preisen, max. 3800 Zeichen.
6. **Wunschliste:** Treffer stehen oben unter „⭐ Wunschliste“, Titel beginnt mit ⭐,
   Priorität 5. Sonst: wieder da/neu Priorität 4, nur gelistet Priorität 3.
7. Mit `--nachpruefen` (bei allen cron-job.org-Läufen): danach `FAST_SHOPS` alle 5 Minuten bis
   Minute 26 der halben Stunde (`recheck_fast_shops`). Ein Lauf dauert daher ~25 Minuten.

### Wunschliste (`wunschliste.txt`)

Eine Zeile je Zigarre, `#` = Kommentar. Treffer, wenn **jedes** Wort im Namen vorkommt;
Groß-/Kleinschreibung und Akzente egal; Wörter ab 3 Buchstaben dürfen Wortanfang sein
(„Corona“ → „Coronas“); Zahlen exakt; `N°2`/`Nr. 2` → `no 2`; Packungsangaben wie `1'S`, `10er`,
`1 Stück` zählen nicht. `-Wort` schließt aus („Montecristo Edmundo -Petit“). „Conno“ deckt beide
Schreibweisen von Connoisseur ab, „A T“ steht für A/T. Stand anzeigen:
`python waechter.py --wuensche`.

Der Nutzer pflegt seine Auswahl auf einer privaten Artifact-Seite „Habanos-Wunschliste“
(Speicher-Dokument `wunsch/auswahl`). Bei „Wunschliste übernehmen“: dort lesen und daraus kurze,
shopübergreifende Einträge für `wunschliste.txt` bauen, Treffer gegen `state.json` prüfen.

## Betrieb

- **Takt:** cron-job.org ruft alle 30 Minuten (:00/:30 deutscher Zeit) per
  `POST https://api.github.com/repos/linusmw/habanos-waechter/actions/workflows/waechter.yml/dispatches`
  mit Body `{"ref":"main"}` auf. Header: `Accept: application/vnd.github+json`,
  `Authorization: Bearer <token>`, `X-GitHub-Api-Version: 2022-11-28`,
  `Content-Type: application/json`.
- **Token:** Fine-grained, nur „Actions: Read and write“ für dieses Repo,
  **läuft am 30.09.2027 ab** → neu erstellen und in cron-job.org eintragen
  (Ablaufdatum beim Erstellen höchstens ein Jahr in die Zukunft, sonst tut der Knopf nichts).
  API-Version 2022-11-28 wird laut GitHub ab 10.03.2028 nicht mehr unterstützt.
- **Reserve:** GitHub-Zeitplan `11 */3 * * *` (eigene Concurrency-Gruppe pro Ereignistyp,
  ohne Nachprüfung); dabei läuft auch `neuheiten.py`. GitHub startet ihn oft stark verspätet;
  läuft gerade ein Takt-Lauf oder startete einer vor <40 Min., prüft die Reserve **keine Shops**
  (Schritt „Läuft der Takt gerade?“), sonst gab es doppelte Pushes und überschriebene
  `verlauf.csv`-Zeilen (5 Fälle bis 14.11.2026).
- **Speichern:** Wird der Push abgelehnt (anderer Lauf hat inzwischen gespeichert), holt der
  Schritt den neuen Stand mit `git pull --rebase -X theirs` und versucht es bis zu 3×.
  Eigene Pushes während eines laufenden Laufs sind dadurch unkritisch.
- **Secrets:** `NTFY_TOPIC` (Thema in der ntfy-App des Nutzers), optional `NTFY_TOKEN`.
- **Workflow-Eingaben:** `test_push` (nur Testnachricht), `neuheiten` (Neuheiten sofort).

### Lauf auslösen und prüfen

```bash
gh api -X POST repos/linusmw/habanos-waechter/actions/workflows/waechter.yml/dispatches \
  -f ref=main -F 'inputs[test_push]=false'
gh api "repos/linusmw/habanos-waechter/actions/workflows/waechter.yml/runs?per_page=5" \
  -q '.workflow_runs[]|"\(.created_at) \(.event) \(.status) \(.conclusion)"'
```

Die Logs einzelner Läufe sind über den Proxy oft nicht abrufbar; den Erfolg erkennt man an
`conclusion`, neuen Commits und dem Inhalt von `state.json`/`verlauf.csv` nach `git pull`.
Gesundheitscheck: in `state.json` je Shop `last_ok_day`, `failures`, `last_error`.

### Lokal

```bash
pip install -r requirements.txt
python waechter.py --dry-run      # nur anzeigen
python waechter.py --status       # verfügbare Artikel
python waechter.py --wuensche     # Stand der Wunschliste
python auswertung.py              # Auswertung auf die Konsole
python neuheiten.py --dry-run
python -m pytest -q
```

Commits im Namen des Nutzers:
`git -c user.name="linusmw" -c user.email="linusmw@users.noreply.github.com" commit …`

## Entscheidungen und Verlauf (damit nichts doppelt diskutiert wird)

- 20.10.2026 Start mit 3 Shops, schnell auf 14, am 23.10. auf 21 erweitert.
- Eine Nachricht **pro Shop** statt pro Zigarre (Wunsch des Nutzers).
- Zubehör- und Nicht-Havanna-Filter für alle Shops (23.10.).
- 5-Minuten-Nachprüfung (25.10.): Anlass war eine Bolívar Royal Coronas bei Wolsdorff, die
  zwischen zwei 30-Minuten-Läufen kam und wieder ging (der Nutzer hat sie gekauft).
  Nobbis kam am 04.11. dazu.
- **Keine Ruhezeit für Wiederholungen:** am 04.11. eingebaut und auf Wunsch des Nutzers sofort
  wieder entfernt. Jede Rückkehr wird gemeldet.
- Zigarrentraum: eine mehrtägige Sonderaktion (13.–15.10.2026, jeden Tag eine andere Zigarre)
  ist aus `historie.csv` herausgenommen, weil sie das Muster verfälscht.

- **Nachtausbau (23.12.2026):** 20 neue Shops, Herzog repariert, Tabak-Kontor und habanos-zigarren.com deaktiviert,
  tägliche Ausfall-Erinnerung. Ob die neuen Shops auch GitHub-Server zulassen, war lokal nicht prüfbar:
  nach dem ersten Lauf in `state.json` auf `failures`/`last_error` schauen; wer mit 403 antwortet, wird deaktiviert.
- **Stille Shops geprüft (23.12.2026):** Brinkmann liest richtig (14 von 14 Artikeln, dort ändert sich
  nur selten etwas). Tabacstore liest richtig: Der Filter „sofort verfügbar“ lässt nur dauerhaft
  lieferbare Zigarillos (Club, Mini, Short …) weg, alle lieferbaren Zigarren sind drin. Dalay hatte einen
  Lesefehler: Der Filter `?availability=1` verschweigt Artikel, von denen nur einzelne Packungen da
  sind, und ist per robots.txt untersagt → `fetch_dalay` liest die ganze Kategorie.

- **Alle alten Shops gegengeprüft (23.12.2026):** Stichproben von Name, Preis und Lagerstand stimmen. Paul Bugge
  und Peter Heinrichs hatten seit Oktober kein Ereignis: Dort ist wirklich alles ausverkauft.
- **robots.txt (23.12.2026):** Zigarrentraum (`/wp-json/`), Wolsdorff und Falkum (`/*?`) untersagen Adressen, die
  der Bot nutzt. Entscheidung vom 23.12.2026: Alle drei bleiben vorerst unverändert drin (Falkum mit allen Artikeln); bei Wolsdorff und Zigarrentraum fragt der Nutzer selbst an. Falkum ginge über die Markenseiten
  `/de/zigarren/habanos/<marke>.html` (Liste in der sitemap.xml), dabei fehlen etwa 3 von 234 Artikeln.

## Bekannte Muster (Stand Mitte November 2026)

- **Wolsdorff:** Wareneingang **freitags gegen 13 Uhr**, vier Wochen in Folge (23.10., 30.10.,
  06.11., 13.11.), 7–9 Zigarren; Ware teils nach Minuten weg (Ramón Allones No. 3: 6 Minuten).
  Gelegentlich auch Montagmorgen.
- Über alle Shops: Donnerstag und Freitag sind die stärksten Tage, meist 12–15 Uhr.
- Nobbis: Eingänge um 13:30 Uhr unter der Woche. Casa Benden: einzelne Restbestände.
  Cigarrenversand24: Bestand springt oft zwischen verfügbar und ausverkauft.
- Neuheiten (Shopsystem-Zeitstempel): Zigarrentraum meist dienstags, La Galana freitags
  nachmittags; „wieder online“ bei c-cigars oft mittwochabends.

## Zusätzliche Seiten des Nutzers (claude.ai-Artifacts, privat)

- **Habanos-Nachschubmuster:** Grafik-Seite (Wochentag/Uhrzeit je Shop, Neuheiten). Die Daten
  sind eine Momentaufnahme als hochgeladene CSV; zum Aktualisieren `funde.csv` (historie.csv +
  Zugänge aus verlauf.csv, Casa Benden und CIGARWORLD zusammengefasst) und `neuheiten.csv` neu
  hochladen und die Datensätze `funde`/`neuheiten` umstellen.
- **Habanos-Wunschliste:** Auswahlseite mit allen gelisteten Habanos (Sterne), siehe oben.
