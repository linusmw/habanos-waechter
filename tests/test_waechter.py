import json
from pathlib import Path

import pytest

import waechter as w

FIX = Path(__file__).parent / "fixtures"


def read(name):
    return (FIX / name).read_text(encoding="utf-8")


# ---------------------------------------------------------------- Parser

def test_zigarrentraum_parser():
    products = json.loads(read("zigarrentraum_products.json"))
    variations = json.loads(read("zigarrentraum_variations.json"))
    items = w.parse_zigarrentraum_api(products, variations)
    assert len(items) == 9
    joy = [i for i in items if i.name == "Montecristo Joyitas"]
    assert [(i.pack, i.price, i.available) for i in joy] == [
        ("1er", "11,00 €", True),
        ("25er Kiste", "275,00 €", False),
    ]
    assert joy[0].key == "16190" and joy[0].group == "16189"
    assert joy[0].url.endswith("/montecristo-joyitas/")
    upmann = [i for i in items if i.name == "H.Upmann Half Corona"]
    assert [i.pack for i in upmann] == ["1er", "25er Kiste", "1er aus der Blechdose", "5er Blechdose"]
    assert not any(i.available for i in upmann)
    quai = [i for i in items if i.key == "13575"]
    assert quai[0].name == "Quai D’orsay Coronas Claro"   # HTML-Entity aufgelöst
    assert quai[0].price == "12,00 €" and not quai[0].available


def test_zigarrentraum_missing_variations_is_error():
    products = json.loads(read("zigarrentraum_products.json"))
    with pytest.raises(w.FetchError):
        w.parse_zigarrentraum_api(products, [])   # Joyitas ist vorrätig, Varianten fehlen


def test_casabenden_parser():
    items, total = w.parse_casabenden_lieferbar(read("casabenden_lieferbar.html"))
    assert total == 6
    assert len(items) == 4
    reyes = items[0]
    assert reyes.name == "Trinidad Reyes"
    assert reyes.price == "34,00 €"
    assert reyes.available
    assert reyes.url == "https://www.casabenden.de/zigarren/kuba/regulares/trinidad-reyes-01021_5800"
    assert items[1].name == "Cohiba Edición Limitada 55 Aniversario (2021)"
    assert "Restbestand" in items[1].pack
    assert items[2].price == "ab 80,00 €" and items[2].pack == "3 Varianten"
    assert items[3].price == "476.000,00 €"


def test_brinkmann_parser():
    items = w.parse_brinkmann(read("brinkmann_list.html"))
    assert [i.key for i in items] == ["SW11544", "SW10659", "SW11032"]
    assert items[0].name == "Romeo y Julieta Linea de ORO Dianas Zigarre 20er Kiste"
    assert items[0].price == "1.183,40 €"
    assert items[0].pack == "20 Stück"
    assert all(i.available for i in items)


# ---------------------------------------------------------------- Vergleich

def mk(key, avail, name="Testzigarre", pack="1er", group=None):
    return w.Item(key=key, name=name, pack=pack, price="10,00 €", url="https://x/" + key,
                  available=avail, group=group or key)


ZT = w.SHOPS[0]   # Modus "voll"
CB = w.SHOPS[1]   # Modus "nur_lieferbar"


def test_first_run_no_alerts():
    st = {}
    ev = w.compare(ZT, st, [mk("a", True), mk("b", False)], "t0")
    assert ev == [] and st["initialized"]


def test_back_in_stock_and_new():
    st = {}
    w.compare(ZT, st, [mk("a", False), mk("b", True)], "t0")
    ev = w.compare(ZT, st, [mk("a", True), mk("b", True), mk("c", False, name="Neu EL 2026")], "t1")
    kinds = sorted((e.kind, e.item.key) for e in ev)
    assert kinds == [("neu_nicht_lieferbar", "c"), ("wieder_da", "a")]
    # derselbe Stand erneut: keine doppelten Alarme
    assert w.compare(ZT, st, [mk("a", True), mk("b", True), mk("c", False)], "t2") == []


def test_available_only_shop_disappear_and_return():
    st = {}
    w.compare(CB, st, [mk("x", True)], "t0")
    ev = w.compare(CB, st, [], "t1")                    # ausverkauft -> nur Protokoll
    assert [(e.kind, e.item.key) for e in ev] == [("ausverkauft", "x")]
    assert st["items"]["x"]["available"] is False
    ev = w.compare(CB, st, [mk("x", True)], "t2")     # wieder da
    assert [(e.kind, e.item.key) for e in ev] == [("wieder_da", "x")]


def test_sold_out_then_new_item_is_new():
    st = {}
    w.compare(CB, st, [mk("x", True)], "t0")
    ev = w.compare(CB, st, [mk("x", True), mk("y", True)], "t1")
    assert [(e.kind, e.item.key) for e in ev] == [("neu_oder_wieder", "y")]


def test_plausibility_guards():
    st = {"items": {}, "last_count": 549}
    assert w.plausible(ZT, st, [mk(str(i), False) for i in 100 * [0]][:100])
    assert w.plausible(ZT, st, [mk(str(i), False) for i in range(540)]) is None
    st_cb = {"items": {str(i): {"available": True} for i in range(6)}}
    assert w.plausible(CB, st_cb, []) is not None       # plötzlich alles weg -> verdächtig
    st_cb2 = {"items": {"a": {"available": True}}}
    assert w.plausible(CB, st_cb2, []) is None          # 1 -> 0 ist normal


def test_grouping_by_product():
    events = [w.Event("wieder_da", "zigarrentraum", mk("v1", True, "Joyitas", "1er", group="p1")),
              w.Event("wieder_da", "zigarrentraum", mk("v2", True, "Joyitas", "25er Kiste", group="p1")),
              w.Event("neu", "casabenden", mk("z", True, "Cohiba EL"))]
    groups = w.group_events(events)
    assert len(groups) == 2
    assert w.describe_group(groups[0]) == "• Joyitas: 1er 10,00 €, 25er Kiste 10,00 €"


def test_one_message_per_shop():
    names = {s.id: s.name for s in w.SHOPS}
    ev = [w.Event("wieder_da", "noblego", mk("a1", True, "Cohiba Siglo VI", "10er", group="a")),
          w.Event("wieder_da", "noblego", mk("a2", True, "Cohiba Siglo VI", "Einzeln", group="a")),
          w.Event("wieder_da", "noblego", mk("b", True, "Partagas Serie D No.4", "25er")),
          w.Event("neu", "noblego", mk("c", True, "Trinidad EL 2026", "12er")),
          w.Event("neu_nicht_lieferbar", "noblego", mk("d", False, "Cohiba EL 2026", ""))]
    title, msg, url, tags, prio = w.shop_message("noblego", ev, names)
    assert title == "Noblego: 2 wieder da, 1 neu, 1 neu gelistet"
    assert msg == ("✅ Wieder da\n"
                   "• Cohiba Siglo VI: 10er 10,00 €, Einzeln 10,00 €\n"
                   "• Partagas Serie D No.4: 25er 10,00 €\n\n"
                   "🆕 Neu\n• Trinidad EL 2026: 12er 10,00 €\n\n"
                   "👀 Neu gelistet, noch nicht lieferbar\n• Cohiba EL 2026: 10,00 €")
    assert url == w.SHOP_URLS["noblego"] and prio == 4


def test_single_product_links_to_product():
    names = {s.id: s.name for s in w.SHOPS}
    ev = [w.Event("neu_oder_wieder", "casabenden", mk("x", True, "Trinidad Reyes", ""))]
    title, _, url, _, _ = w.shop_message("casabenden", ev, names)
    assert title == "Casa Benden: 1 neu/wieder da" and url == "https://x/x"


def test_long_message_is_truncated():
    names = {s.id: s.name for s in w.SHOPS}
    ev = [w.Event("wieder_da", "ccigars", mk(f"k{i}", True, f"Zigarre mit langem Namen Nr. {i}", "25er Kiste"))
          for i in range(200)]
    _, msg, _, _, _ = w.shop_message("ccigars", ev, names)
    assert len(msg) <= w.NTFY_MAX_CHARS + 60 and msg.rstrip().endswith("weitere (siehe Shop)")


def test_notify_sends_one_push_per_shop(monkeypatch):
    sent = []
    monkeypatch.setattr(w, "push", lambda title, message, **kw: sent.append(title) or True)
    names = {s.id: s.name for s in w.SHOPS}
    ev = [w.Event("wieder_da", "noblego", mk(f"n{i}", True, f"Zigarre {i}")) for i in range(10)]
    ev += [w.Event("wieder_da", "falkum", mk("f", True, "Cohiba Siglo I")),
           w.Event("ausverkauft", "wolsdorff", mk("x", False))]
    w.notify(ev, names)
    assert sent == ["Noblego: 10 wieder da", "Tabakhaus Falkum: 1 wieder da"]

def test_full_run(monkeypatch, tmp_path):
    monkeypatch.setattr(w, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(w, "LOG_FILE", tmp_path / "verlauf.csv")
    monkeypatch.setattr(w, "PAUSE_BETWEEN_PAGES", 0)
    pushes = []
    monkeypatch.setattr(w, "push", lambda title, message, **kw: pushes.append(title) or True)

    stock = {
        "zigarrentraum": [mk("a", False, "Montecristo No.4"), mk("b", True, "Joyitas")],
        "casabenden": [mk("r", True, "Trinidad Reyes")],
        "brinkmann": "boom",
    }

    def fake(shop_id):
        def f(session):
            data = stock[shop_id]
            if data == "boom":
                raise w.FetchError("HTTP 404")
            return data
        return f

    shops = [w.Shop(s.id, s.name, s.mode, fake(s.id)) for s in w.SHOPS[:3]]
    monkeypatch.setattr(w, "SHOPS", shops)

    assert w.run() == 0                       # Ausgangsbestand
    assert pushes == []
    state = json.loads((tmp_path / "state.json").read_text())
    assert state["shops"]["zigarrentraum"]["initialized"]
    assert state["shops"]["brinkmann"]["failures"] == 1

    stock["zigarrentraum"][0] = mk("a", True, "Montecristo No.4")
    stock["casabenden"] = []
    assert w.run() == 0
    assert pushes == ["Zigarrentraum: 1 wieder da"]   # "ausverkauft" pusht nicht
    log = (tmp_path / "verlauf.csv").read_text(encoding="utf-8").splitlines()
    assert log[0].startswith("zeit_utc;zeit_berlin;wochentag;stunde;shop;ereignis")
    assert any(";Zigarrentraum;wieder_da;Montecristo No.4;" in row for row in log)
    assert any(";Casa Benden;ausverkauft;Trinidad Reyes;" in row for row in log)

    stock["casabenden"] = [mk("r", True, "Trinidad Reyes")]
    for _ in range(4):
        w.run()
    assert "Casa Benden: 1 wieder da" in pushes
    assert "Problem mit Brinkmann Finest" in pushes   # nach 6 Fehlläufen genau eine Warnung
    assert pushes.count("Problem mit Brinkmann Finest") == 1

    stock["brinkmann"] = [mk("s1", True, "Cohiba Panatelas")]
    w.run()
    assert "Brinkmann Finest wieder erreichbar" in pushes
    # erster erfolgreicher Brinkmann-Lauf = Ausgangsbestand, kein "neu"-Alarm
    assert not any("Panatelas" in p for p in pushes)


def _ausfall_setup(monkeypatch, shops_down, sent):
    names = {"herzog": "Zigarren Herzog", "noblego": "Noblego", "falkum": "Tabakhaus Falkum"}
    clock = ["2026-12-10T08:30:00+00:00"]
    item = w.Item("k", "Cohiba Siglo I", "", "", "u", True)

    def fake(shop_id):
        def fetch(session):
            if shop_id in shops_down:
                raise w.FetchError("kaputt")
            return [item]
        return fetch

    monkeypatch.setattr(w, "SHOPS", [w.Shop(i, n, "voll", fake(i)) for i, n in names.items()])
    monkeypatch.setattr(w, "now_iso", lambda: clock[0])
    monkeypatch.setattr(w, "push", lambda title, message, **kw: sent.append((title, message)) or True)
    return clock


def test_failure_reminder_once_per_day(monkeypatch):
    down, sent = {"herzog", "noblego"}, []
    clock = _ausfall_setup(monkeypatch, down, sent)
    w.STATE_FILE.write_text(json.dumps({"shops": {
        "herzog": {"items": {}, "failures": 4109, "last_ok_day": "2026-12-08"},
        "noblego": {"items": {}, "failures": 40}}}), encoding="utf-8")
    clock[0] = "2026-12-10T07:30:00+00:00"          # 8:30 Uhr deutscher Zeit: noch still
    w.run()
    assert sent == []
    clock[0] = "2026-12-10T08:30:00+00:00"
    w.run()
    w.run(only=["falkum"])                          # Nachprüfung am selben Tag: keine zweite
    assert [t for t, _ in sent] == ["2 Shops fallen weiter aus"]
    assert "• Zigarren Herzog: zuletzt gelesen 08.12.2026" in sent[0][1]
    assert "• Noblego: zuletzt gelesen noch nie" in sent[0][1]
    assert "Falkum" not in sent[0][1]
    down.discard("noblego")
    clock[0] = "2026-12-11T08:30:00+00:00"
    w.run()
    assert [t for t, _ in sent[1:]] == ["Noblego wieder erreichbar", "1 Shop fällt weiter aus"]
    down.clear()
    clock[0] = "2026-12-12T08:30:00+00:00"
    w.run()
    assert [t for t, _ in sent[3:]] == ["Zigarren Herzog wieder erreichbar"]


def test_failure_reminder_waits_a_day_after_first_warning(monkeypatch):
    sent = []
    clock = _ausfall_setup(monkeypatch, {"herzog"}, sent)
    for _ in range(12):
        w.run()
    assert [t for t, _ in sent] == ["Problem mit Zigarren Herzog"]
    clock[0] = "2026-12-11T08:30:00+00:00"
    w.run()
    assert [t for t, _ in sent[1:]] == ["1 Shop fällt weiter aus"]


def test_failure_reminder_retries_when_push_fails(monkeypatch):
    sent = []
    _ausfall_setup(monkeypatch, {"herzog"}, sent)
    w.STATE_FILE.write_text(json.dumps({"shops": {"herzog": {"items": {}, "failures": 9}}}), encoding="utf-8")
    monkeypatch.setattr(w, "push", lambda *a, **kw: False)
    w.run()
    assert "failure_reminder_day" not in json.loads(w.STATE_FILE.read_text(encoding="utf-8"))
    monkeypatch.setattr(w, "push", lambda title, message, **kw: sent.append(title) or True)
    w.run()
    assert sent == ["1 Shop fällt weiter aus"]


def test_failure_reminder_ignores_deactivated_shops():
    state = {"shops": {"tabakkontor": {"failures": 1160, "last_ok_day": "2026-11-28"}}}
    assert "tabakkontor" not in {s.id for s in w.SHOPS}
    assert w.failure_reminder(state, w.SHOPS, "2026-12-10T12:00:00+00:00") is None


def test_status_hides_deactivated_shops(capsys):
    old = {"items": {"1": {"name": "Cohiba Siglo I", "available": True}}}
    w.STATE_FILE.write_text(json.dumps({"shops": {"tabakkontor": old, "noblego": old}}), encoding="utf-8")
    w.show_status()
    out = capsys.readouterr().out
    assert "Noblego: 1 verfügbar" in out and "tabakkontor" not in out


def test_herzog_uses_renamed_collection(monkeypatch):
    """Die Kategorie 'kuba' heißt seit 08.12.2026 'kubanische-zigarren'."""
    monkeypatch.setattr(w, "PAUSE_BETWEEN_PAGES", 0)
    urls = []

    def fake_get_json(session, url, timeout=30):
        urls.append(url)
        page = {"id": 1, "handle": "reyes", "title": "Reyes", "vendor": "Trinidad",
                "variants": [{"id": 9, "title": "Einzelzigarre", "price": "34", "available": True}]}
        return {"products": [page] if "page=1" in url else []}, {}

    monkeypatch.setattr(w, "get_json", fake_get_json)
    shop = next(s for s in w.SHOPS if s.id == "herzog")
    assert [(i.key, i.name) for i in shop.fetch(None)] == [("9", "Trinidad Reyes")]
    assert all("/collections/kubanische-zigarren/" in u for u in urls)


def test_bot_json_matches_shops():
    """bot.json ist der Steckbrief für die Bot-Zentrale: Shopnamen müssen zu SHOPS passen."""
    manifest = json.loads((Path(w.__file__).with_name("bot.json")).read_text(encoding="utf-8"))
    assert manifest["shops"] == {s.id: s.name for s in w.SHOPS}
    assert set(manifest["ohne_lagerstand"]) == {s.id for s in w.SHOPS if s.mode == "nur_neu"}
    for f in manifest["dateien"].values():
        assert (Path(w.__file__).with_name(f)).exists(), f


def test_shop_order_fast_first():
    order = [s.id for s in w.shop_order(w.SHOPS)]
    assert order[:len(w.FAST_SHOPS)] == w.FAST_SHOPS
    rest = [s.id for s in w.SHOPS if s.id not in w.FAST_SHOPS]
    assert order[len(w.FAST_SHOPS):] == rest          # übrige Reihenfolge bleibt
    assert sorted(order) == sorted(s.id for s in w.SHOPS)


def test_run_pushes_fast_shop_without_waiting_for_slow_shops(monkeypatch, tmp_path):
    import threading
    monkeypatch.setattr(w, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(w, "LOG_FILE", tmp_path / "verlauf.csv")
    calls = []
    slow_may_finish = threading.Event()

    def fake_push(title, message, **kw):
        calls.append(("push", title))
        slow_may_finish.set()          # der langsame Shop wird erst nach dieser Meldung fertig
        return True
    monkeypatch.setattr(w, "push", fake_push)
    stock = {"noblego": [mk("n", True, "Cohiba Siglo I")],
             "wolsdorff": [mk("x", False, "Ramón Allones No. 3")]}

    def fake(shop_id):
        def f(session):
            if shop_id == "noblego" and stock["wolsdorff"][0].available:
                assert slow_may_finish.wait(5), "Wolsdorff-Meldung wartet auf Noblego"
            calls.append(("gelesen", shop_id))
            return stock[shop_id]
        return f

    by_id = {s.id: s for s in w.SHOPS}
    shops = [w.Shop(i, by_id[i].name, by_id[i].mode, fake(i)) for i in ("noblego", "wolsdorff")]
    monkeypatch.setattr(w, "SHOPS", shops)

    w.run()                                            # Ausgangsbestand
    stock["wolsdorff"] = [mk("x", True, "Ramón Allones No. 3")]
    calls.clear()
    w.run()
    assert calls == [("gelesen", "wolsdorff"), ("push", "Wolsdorff: 1 wieder da"), ("gelesen", "noblego")]
    state = json.loads((tmp_path / "state.json").read_text())
    assert state["shops"]["noblego"]["last_count"] == 1 and state["shops"]["wolsdorff"]["items"]["x"]["available"]


def test_zigarrentraum_null_attributes():
    products = json.loads(read("zigarrentraum_products.json"))
    items = w.parse_zigarrentraum_api(products, json.loads(read("zigarrentraum_variations.json")))
    medio = {i.key: i for i in items if i.name == "Cohiba Medio Siglo"}
    assert medio["23839"].pack == ""             # Wert fehlt im Shop -> leer, kein Absturz
    assert medio["23840"].pack == "25er Kiste"   # leere "Intensität" wird übersprungen


# ---------------------------------------------------------------- neue Shops

def test_noblego_parser():
    items, total = w.parse_noblego(read("noblego_page.html"))
    assert total == 417
    by = {(i.name, i.pack): i for i in items}
    assert by[("Cohiba White Club Cigarillos", "20er")].available
    assert by[("Cohiba White Club Cigarillos", "20er")].price == "22,21 €"
    assert not by[("Bolivar Belicoso Fino", "25er")].available
    assert by[("Bolivar Belicoso Fino", "Einzeln")].available            # Packung einzeln auf Lager
    assert by[("Bolivar Belicoso Fino", "25er")].price == "523,80 €"
    assert not by[("Bolivar Coronas Gigantes", "Einzeln")].available     # "aufgeraucht"
    assert by[("Ohne Packungsliste", "")].price == "9,90 €"
    assert by[("Bolivar Belicoso Fino", "Einzeln")].key == "https://www.noblego.de/bolivar-belicoso-fino/#Einzeln"
    assert len(items) == 6


def test_zigarrede_parser():
    items, total = w.parse_zigarrede(read("zigarrede_page.html"))
    assert total == 174
    assert [(i.key, i.name, i.available, i.price) for i in items] == [
        ("1768", "Trinidad Reyes", True, "ab 34,00 €"),
        ("4838", "Guantanamera Cristales", False, "ab 2,65 €"),
    ]   # das Widget "Villiger Virginia" gehört nicht zur Kategorie


def test_wolsdorff_parser():
    items = w.parse_shopware_listing(read("wolsdorff_page.html"))
    assert [(i.name, i.available, i.price) for i in items] == [
        ("Cohiba 55 Aniversario Edición Limitada 2021", True, "ab 330,80 €"),
        ("Bolivar Belicosos Finos Single 1'S", False, "21,60 €"),
    ]
    assert items[1].key == "69e5c7fdf70850e272d3d879bd81a1d3"


def test_tabacstore_parser():
    items = w.parse_tabacstore(read("tabacstore_lieferbar.html"))
    got = [(i.name, i.pack, i.available) for i in items]
    assert got == [
        ("Trinidad Media Luna", "12er Gebinde", True),
        ("Trinidad Media Luna", "Einzel", False),
        ("Cohiba 1492 Siglo II", "5er Gebinde", True),
        ("Cohiba 1492 Siglo II", "25er Kiste", False),
        ("Cohiba 1492 Siglo II", "Einzel", True),
        ("Testprodukt ohne Varianten", "", True),
    ]
    assert items[0].key == "https://www.tabacstore.de/trinidad-media-luna/fa6452120.1"
    assert items[0].price == "516,00 €" and items[1].price == ""
    assert items[0].group == items[1].group == "0194dfc426017143bc6dab3a292d5b42"


def test_jtl_parsers():
    zs = w.parse_jtl_list(read("zigarrenschachtel_lieferbar.html"))
    assert [(i.name, i.price) for i in zs] == [
        ("Guantanamera Decimos", "ab 2,00 €"),
        ("Cohiba Siglo de Oro Ano Chino", "1.250,00 €"),
    ]
    dl = w.parse_jtl_list(read("dalay_lieferbar.html"))
    assert [(i.name, i.pack, i.price) for i in dl] == [
        ("Romeo y Julieta Short Churchills Reserva 2019 Cosecha", "nur einzelne Packungen", "ab 140,00 €"),
        ("Trinidad Wide Short", "", "19,80 €"),
    ]
    assert all(i.available for i in zs + dl)


def test_collect_pages_stops_when_shop_repeats_last_page(monkeypatch):
    pages = {1: ["a", "b"], 2: ["c"], 3: ["c"], 4: ["c"]}   # Shop wiederholt die letzte Seite
    calls = []
    monkeypatch.setattr(w, "PAUSE_BETWEEN_PAGES", 0)
    monkeypatch.setattr(w, "get", lambda s, url, allow_404=False: calls.append(url) or url)
    parse = lambda url: [mk(k, True) for k in pages[int(url)]]
    items, _ = w.collect_pages(None, lambda p: str(p), parse)
    assert [i.key for i in items] == ["a", "b", "c"] and calls == ["1", "2", "3"]


# ---------------------------------------------------------------- Fachhändler

def test_peterheinrichs_parser():
    items = w.parse_shopware_listing(read("peterheinrichs_page.html"))
    assert [(i.key, i.name, i.available, i.price) for i in items] == [
        ("a30e9a5979934d99bca0010000029081", "Trinidad Wide Short", False, "19,80 €"),
        ("a30e9a5979934d99bca0010000025772", "H.Upmann Jar Humidor", True, "270,00 €"),
    ]


def test_falkum_parser():
    items, total = w.parse_falkum(read("falkum_page.html"))
    assert total == 239
    assert [(i.key, i.name, i.available, i.price) for i in items] == [
        ("AC-PJPAR", "Habanos Jar Partagas", True, "270,00 €"),
        ("ZI-HAQD50A", "Quai d'Orsay Especial d'Orsay (50 Anos)", False, "50,00 €"),
    ]


def test_shopify_parser():
    items = w.parse_shopify(json.loads(read("shopify_products.json")), "https://c-cigars.de")
    assert [(i.name, i.pack, i.price, i.available) for i in items] == [
        ("Cohiba White Mini Zigarillos", "", "18,90 €", True),
        ("Montecristo Short", "Einzeln verpackt", "4,50 €", True),
        ("Montecristo Short", "10er Kiste", "45,00 €", False),
        ("Romeo y Julieta - No. 1 Tubos", "", "17,30 €", False),
    ]
    assert items[0].url == "https://c-cigars.de/products/cohiba-white-mini-20-stuck"
    assert items[2].url.endswith("?variant=47378710820002")
    assert items[1].group == items[2].group


def test_epages_parser():
    items = w.parse_epages(json.loads(read("epages_products.json")))
    assert [(i.name, i.available, i.price) for i in items] == [
        ("Cohiba Club", True, "20,60 €"), ("Bolivar Belicosos Finos", False, "13,20 €")]
    assert items[0].url.startswith("https://www.habanos-zigarren.com/epages/")


def test_odoo_parser():
    items = w.parse_odoo(read("dominique_page.html"))
    assert [(i.key, i.name, i.price, i.available) for i in items] == [
        ("21346", "Partagas Serie Mini - Pack Of 20 Cigarillos", "11,20 €", True),
        ("21339", "Partagas Linea Maestra Maestro - Box Of 20 Cigars", "1.700,00 €", True),
    ]
    assert items[0].url == "https://www.dominiquelondon.de/shop/21346-partagas-serie-mini-pack-of-20-cigarillos-21346"


def test_news_only_mode():
    shop = next(s for s in w.SHOPS if s.mode == "nur_neu")
    st = {}
    w.compare(shop, st, [mk("a", True)], "t0")
    assert w.compare(shop, st, [], "t1") == []                    # Seite fehlt mal -> nichts
    assert st["items"]["a"]["available"] is True
    assert w.compare(shop, st, [mk("a", True)], "t2") == []       # kein "wieder da"
    ev = w.compare(shop, st, [mk("a", True), mk("b", True)], "t3")
    assert [(e.kind, e.item.key) for e in ev] == [("neu", "b")]


# ---------------------------------------------------------------- Verlauf

def test_duration_until_sold_out():
    st = {}
    w.compare(ZT, st, [mk("a", False)], "2026-10-20T08:00:00+00:00")
    w.compare(ZT, st, [mk("a", True)], "2026-10-20T08:30:00+00:00")          # wieder da
    ev = w.compare(ZT, st, [mk("a", False)], "2026-10-21T10:00:00+00:00")    # 25,5 h später weg
    assert [(e.kind, e.hours_available) for e in ev] == [("ausverkauft", 25.5)]


def test_baseline_stock_has_unknown_duration():
    st = {}
    w.compare(CB, st, [mk("a", True)], "2026-10-20T08:00:00+00:00")         # Ausgangsbestand
    ev = w.compare(CB, st, [], "2026-10-20T12:00:00+00:00")
    assert ev[0].kind == "ausverkauft" and ev[0].hours_available is None


def test_log_file_format(tmp_path):
    path = tmp_path / "verlauf.csv"
    ev = [w.Event("wieder_da", "noblego", mk("k", True, "Cohiba Siglo VI", "10er")),
          w.Event("ausverkauft", "noblego", mk("k", False, "Cohiba Siglo VI", "10er"), 3.5)]
    w.log_events(ev, "2026-10-23T18:26:00+00:00", {"noblego": "Noblego"}, path)
    w.log_events(ev[:1], "2026-10-24T06:56:00+00:00", {"noblego": "Noblego"}, path)
    rows = path.read_text(encoding="utf-8").splitlines()
    assert len(rows) == 4                                   # Kopfzeile nur einmal
    assert rows[1].split(";")[:7] == ["2026-10-23T18:26:00+00:00", "2026-10-23 20:26", "Fr", "20",
                                      "Noblego", "wieder_da", "Cohiba Siglo VI"]
    assert rows[2].split(";")[9] == "3,5"


def test_available_only_shop_new_item_is_new_or_back():
    st = {}
    w.compare(CB, st, [mk("x", True)], "t0")
    ev = w.compare(CB, st, [mk("x", True), mk("y", True)], "t1")
    assert [(e.kind, e.item.key) for e in ev] == [("neu_oder_wieder", "y")]
    title, _, _, _, _ = w.shop_message("casabenden", ev, {s.id: s.name for s in w.SHOPS})
    assert title == "Casa Benden: 1 neu/wieder da"


def test_cigarworld_ignores_carousel():
    items, total = w.parse_casabenden_lieferbar(read("cigarworld_lieferbar.html"),
                                                "https://www.cigarworld.de")
    assert total == 7
    assert [(i.name, i.price) for i in items] == [
        ("Trinidad Reyes", "34,00 €"),
        ("Romeo y Julieta De Oro Hidalgos", "65,00 €"),
    ]
    assert items[0].url == "https://www.cigarworld.de/zigarren/kuba/regulares/trinidad-reyes-01021_5800"
    assert "Restbestand" in items[1].pack


def test_starkezigarren_ignores_slider():
    items = w.parse_jtl_list(read("starkezigarren_lieferbar.html"))
    assert [(i.name, i.price) for i in items] == [
        ("Partagas Linea Maestra Geschenkbox", "450,00 €"),
        ("Trinidad Short", "ab 1,70 €"),
    ]


def test_every_shop_has_click_url():
    assert {s.id for s in w.SHOPS} <= set(w.SHOP_URLS)


def test_shopify_brand_from_vendor():
    data = {"products": [{"id": 1, "handle": "reyes", "title": "Reyes", "vendor": "Trinidad",
                          "variants": [{"id": 9, "title": "Einzelzigarre", "price": "17.50",
                                        "available": True}]},
                         {"id": 2, "handle": "x", "title": "Cohiba Siglo VI", "vendor": "Cohiba",
                          "variants": [{"id": 8, "title": "Default Title", "price": "60",
                                        "available": False}]}]}
    items = w.parse_shopify(data, "https://zigarren-herzog.com", brand_from_vendor=True)
    assert [i.name for i in items] == ["Trinidad Reyes", "Cohiba Siglo VI"]
    assert w.parse_shopify(data, "https://c-cigars.de")[0].name == "Reyes"


def test_accessory_filter():
    names = ["Dupont Megajet Feuerzeug Cohiba 55", "Dupont Humidor Cohiba 55",
             "Lederetui Cohiba 2020 - 2 Cigars", "Trinidad Short", "Partagas Linea Maestra Geschenkbox",
             "Cohiba Short Year of the Snake 88er-Kiste"]
    assert [n for n in names if not w.is_accessory(mk("x", True, n))] == [
        "Trinidad Short", "Partagas Linea Maestra Geschenkbox", "Cohiba Short Year of the Snake 88er-Kiste"]


def test_dalay_category_parser():
    items, total = w.parse_dalay(read("dalay_kategorie.html"))
    assert total == 284
    got = {i.name: (i.available, i.pack, i.price) for i in items}
    assert got == {
        "Montecristo Short - Year of the Snake - Limited Edition": (True, "", "116,40 €"),   # Etikett "Bestseller"
        "H.Upmann Jar (Porzellantopf) (LEER)": (True, "", "250,00 €"),
        "Trinidad Robusto Extra 55 Aniversario": (False, "", "ab 75,00 €"),                   # "Demnächst bei uns"
        "Cohiba Behike Selección": (False, "", "1.800,00 €"),   # versteckte Angabe sagt fälschlich True
        "Cohiba Panetelas": (True, "nur einzelne Packungen", "ab 31,00 €"),
    }


def _dalay_pages(monkeypatch, pages, total):
    calls = []
    monkeypatch.setattr(w, "PAUSE_BETWEEN_PAGES", 0)
    monkeypatch.setattr(w, "_dalay_last", {"time": None, "rest": []})

    def fake_get(session, url, allow_404=False):
        n = int(url.rsplit("_s", 1)[1]) if "_s" in url else 1
        calls.append(n)
        assert "availability" not in url                # untersagt die robots.txt
        return str(n if n in pages else 1)              # hinter dem Ende kommt wieder Seite 1

    monkeypatch.setattr(w, "get", fake_get)
    monkeypatch.setattr(w, "parse_dalay", lambda html: (list(pages[int(html)]), total))
    return calls


def test_dalay_full_read_then_only_first_page(monkeypatch):
    pages = {1: [mk("a", True), mk("b", False)], 2: [mk("c", False)], 3: [mk("d", True)]}
    calls = _dalay_pages(monkeypatch, pages, 4)
    assert [i.key for i in w.fetch_dalay(None)] == ["a", "d"]
    calls.clear()
    pages[1] = [mk("c", True), mk("b", False)]          # a ausverkauft, c neu da
    assert [i.key for i in w.fetch_dalay(None)] == ["c", "d"]
    assert calls == [1]
    w._dalay_last["time"] -= w.DALAY_FULL_EVERY         # nächster halbstündlicher Lauf
    pages[2], pages[3] = [mk("a", False)], [mk("d", False)]
    assert [i.key for i in w.fetch_dalay(None)] == ["c"]


def test_dalay_incomplete_list_is_error(monkeypatch):
    _dalay_pages(monkeypatch, {1: [mk("a", True)]}, 284)
    with pytest.raises(w.FetchError):
        w.fetch_dalay(None)


def _short(items):
    return [(i.key, i.name, i.price, i.available) for i in items]


def test_magento_grid_parser():
    items, total = w.parse_magento_grid(read("selectedcigars_page.html"))
    assert total == 323
    assert _short(items) == [("433", "Montecristo - Petit No.2", "ab 15,20 €", False)]
    items, _ = w.parse_magento_grid(read("selectedcigars_cutter.html"))     # lieferbare Ware
    assert [i.available for i in items] == [True]
    items, _ = w.parse_magento_grid(read("lcdhstuttgart_page.html"))
    assert _short(items) == [("4766", "Romeo y Julieta Linea de Oro Dianas", "ab 63,00 €", True),
                             ("1653", "Bolivar Royal Coronas", "ab 18,00 €", False)]


def test_lcdh_stuttgart_returns_only_available(monkeypatch):
    urls = []
    monkeypatch.setattr(w, "get", lambda s, url, allow_404=False: urls.append(url) or read("lcdhstuttgart_page.html"))
    assert [i.key for i in w.fetch_lcdh_stuttgart(None)] == ["4766"]
    assert urls == ["https://www.casadelhabano-stuttgart.de/zigarren.html"]     # kein Blättern
    monkeypatch.setattr(w, "get", lambda s, url, allow_404=False: "<html></html>")
    with pytest.raises(w.FetchError):
        w.fetch_lcdh_stuttgart(None)


def test_shopware_sold_out_variants():
    out = [i for f in ("zechbauer_page.html", "helgoland_page.html")
           for i in w.parse_shopware_listing(read(f))]
    assert [(i.name, i.price, i.available) for i in out] == [
        ("Vegas Robaina Famosos", "ab 13,70 €", False),
        ("Montecristo Linea 1935 Maltes 20er", "1.125,20 €", False)]       # ohne Streichpreis
    there = [i for f in ("zechbauer_nicaragua.html", "helgoland_nicaragua.html")
             for i in w.parse_shopware_listing(read(f))]
    assert [i.available for i in there] == [True, True]


def test_shopware_sale_price():
    items = w.parse_shopware_listing(read("tabakwelt_page.html"))
    assert [(i.name, i.price, i.available) for i in items] == [("Trinidad Short Zigarren", "16,49 €", True)]


def test_tabakhaus24_parser():
    base = "https://www.tabakhaus24.de/"
    assert _short(w.parse_tabakhaus24(read("tabakhaus24_page.html"))) == [
        (base + "Cohiba-Behike-52", "Cohiba Behike 52", "ab 120,00 €", False),
        (base + "Cohiba-Siglo-de-Oro-Ano-Chino_2", "Cohiba Siglo de Oro (Año Chino)", "ab 240,00 €", True)]


def test_brucker_parser():
    # Die eingeblendete Werbung (Villiger, Deutschland) fehlt mit Absicht
    assert _short(w.parse_brucker(read("tabakbrucker_page.html"))) == [
        ("316377", "Trinidad Coloniales Zigarre", "48,50 €", True),
        ("316548", "Montecristo Edmundo Zigarre", "26,30 €", False),
        ("310369", "Cohiba White Mini Zigarillos 20 Stk.", "18,90 €", False)]


def test_lightspeed_parser_and_paging(monkeypatch):
    data = json.loads(read("lacasadetabaco_products.json"))
    items, total = w.parse_lightspeed(data, "https://www.lacasadetabaco.de")
    assert total == 190
    got = {i.name: (i.available, i.price) for i in items}
    assert got["Cohiba Club"] == (False, "22,90 €")
    assert got["Romeo y Julieta Linea de Oro Dianas"] == (True, "63,00 €")
    assert "Punch Mini" in got                                # Marke wird vorangestellt
    monkeypatch.setattr(w.time, "sleep", lambda s: None)
    monkeypatch.setattr(w, "get_json", lambda s, url, timeout=30: (data, {}))
    with pytest.raises(w.FetchError):                          # 190 gemeldet, viel weniger gelesen
        w.fetch_lacasadetabaco(None)


def test_humidorado_parser(monkeypatch):
    items = w.parse_humidorado(read("humidorado_page.html"))
    assert [(i.name, i.price, i.available) for i in items] == [
        ("Trinidad Reyes", "34,00 €", True), ("Trinidad Vigia", "53,00 €", False),
        ("Cohiba Mini Limited Edition", items[2].price, True)]
    monkeypatch.setattr(w, "get", lambda s, url, allow_404=False: read("humidorado_page.html"))
    assert len(w.fetch_humidorado(None)) == 2


def test_peterheinrichs_reads_brand_pages_without_query(monkeypatch):
    monkeypatch.setattr(w, "PAUSE_BETWEEN_PAGES", 0)
    start = "https://www.peterheinrichs.de/zigarren/kuba/"
    brands = [f"{start}marke{n}/" for n in range(16)]
    calls = []

    def fake_get(session, url, allow_404=False):
        calls.append(url)
        links = "".join(f'<a href="{b}">x</a>' for b in brands + [start + "?p=2", start + "marke1/unter/"])
        return links + read("peterheinrichs_page.html")

    monkeypatch.setattr(w, "get", fake_get)
    items = w.fetch_peterheinrichs(None)
    assert calls == [start] + brands and not any("?" in u for u in calls)
    assert len(items) == len({i.key for i in w.parse_shopware_listing(read("peterheinrichs_page.html"))})
    brands[:] = brands[:3]
    with pytest.raises(w.FetchError):
        w.fetch_peterheinrichs(None)


def test_estacion_reads_all_brand_pages(monkeypatch):
    monkeypatch.setattr(w, "PAUSE_BETWEEN_PAGES", 0)
    brands = [f"https://estacion-cigars.de/marke{n}-zigarren-kuba" for n in range(11)]
    calls = []

    def fake_get(session, url, allow_404=False):
        calls.append(url)
        if url.endswith("/zigarren-kuba"):
            return "".join(f'<a href="{b}">x</a><a href="{b}">x</a>' for b in brands)
        return read("estacion_trinidad.html")

    monkeypatch.setattr(w, "get", fake_get)
    got = [(i.name, i.available) for i in w.fetch_estacion(None)]
    assert got == [("Trinidad Reyes", True), ("Trinidad Coloniales", False)]
    assert calls[1:] == brands
    brands[:] = brands[:3]
    with pytest.raises(w.FetchError):
        w.fetch_estacion(None)


def test_rauchlounge_parser():
    assert [(i.name, i.price, i.available) for i in w.parse_rauchlounge(read("rauchlounge_page.html"))] == [
        ("Cohiba Club 20er Zigarillos", "22,90 €", False),
        ("Trinidad Vigia", "50,00 €", True)]


def test_traeber_parser_and_filter(monkeypatch):
    items, total = w.parse_traeber(read("traeber_page.html"))
    assert total == 4
    assert [(i.key, i.name, i.pack, i.price, i.available) for i in items] == [
        ("243", "Partagas 8-9-8", "", "625,00 €", False),
        ("2117", "Capitol Casino", "", "115,00 €", True),
        ("4046", "Cohiba Aschenbecher Circus", "", "980,00 €", True),
        ("8572", "Cohiba Robustos AT", "einzeln", "81,50 €", True)]
    monkeypatch.setattr(w, "PAUSE_BETWEEN_PAGES", 0)
    detail = {"text": "Lieferzeit: 3-4 Tage"}
    monkeypatch.setattr(w, "get", lambda s, url, allow_404=False:
                        read("traeber_page.html") if "5th-Avenue" in url else detail["text"])
    got = [(i.key, i.available) for i in w.fetch_traeber(None)]
    assert got == [("243", False), ("8572", True)]                     # kein Zubehör, kein Nicaragua
    detail["text"] = "Artikel zur Zeit nicht auf Lager!"               # Liste veraltet
    assert not any(i.available for i in w.fetch_traeber(None))


def test_cigarrencontor_keeps_only_habanos(monkeypatch):
    def product(n, name):
        return {"id": n, "name": name, "permalink": "u", "is_in_stock": True, "variations": [],
                "prices": {"price": "17000", "currency_minor_unit": 2}}
    urls = []

    def fake_get_json(session, url, timeout=30):
        urls.append(url)
        return [product(1, "COHIBA SIGLO I    5er Schachtel"),
                product(2, "DON THOMAS rothschild Nicaragua 10er Bundle"),
                product(3, "ROMEO y JULIETA  nobles LINEA DE ORO  20er Kiste")], {"X-WP-Total": "3"}

    monkeypatch.setattr(w, "get_json", fake_get_json)
    assert [i.name for i in w.fetch_cigarrencontor(None)] == [
        "COHIBA SIGLO I 5er Schachtel", "ROMEO y JULIETA nobles LINEA DE ORO 20er Kiste"]
    assert "category" not in urls[0]


def test_new_shops_use_honest_user_agent(monkeypatch):
    seen = []
    shop = w.Shop("x", "X", "voll", lambda s: seen.append(s.headers["User-Agent"]) or [], w.BOT_USER_AGENT)
    w.fetch_shop(shop)
    assert seen == [w.BOT_USER_AGENT] and "Chrome" not in w.BOT_USER_AGENT
    ids = [s.id for s in w.SHOPS]
    new = w.SHOPS[ids.index("herzog") + 1:]
    assert len(new) >= 15 and all(s.user_agent == w.BOT_USER_AGENT for s in new)


def test_invisible_characters_removed():
    assert w.text("\ufeff\ufeffRomeo y\u200b Julieta Mini") == "Romeo y Julieta Mini"


def test_first_run_of_new_shop_is_silent(monkeypatch):
    """Ein neuer Shop meldet beim ersten Lauf nichts, auch wenn vieles lieferbar ist."""
    sent = []
    monkeypatch.setattr(w, "SHOPS", [w.Shop("neu", "Neu", m, lambda s: [mk("a", True), mk("b", False)])
                                     for m in ("voll",)])
    monkeypatch.setattr(w, "push", lambda *a, **kw: sent.append(a) or True)
    w.run()
    w.run()
    assert sent == [] and not w.LOG_FILE.exists()


def test_paulbugge_parser():
    items = w.parse_paulbugge(read("paulbugge_page.html"))
    assert [(i.name, i.pack, i.price, i.available) for i in items] == [
        ("Punch Triunfo", "limitiert auf 5 Zigarren", "13,90 €", False),
        ("Montecristo Open Slam", "", "25,00 €", True),
    ]
    assert items[1].url.startswith("https://www.paul-bugge.com/zigarren/havana/")


def test_oxid_parser():
    items = w.parse_oxid(read("cigarrenversand24_page.html"))
    assert [(i.key, i.name, i.price, i.available) for i in items] == [
        ("aaa111", "Trinidad Reyes", "ab 34,00 €", True),
        ("bbb222", "Cohiba Siglo VI", "62,00 €", False),
    ]


def test_virtuemart_parser():
    items, subs = w.parse_virtuemart(read("tabakkontor_page.html"), "https://tabak-kontor.de")
    assert subs == ["https://tabak-kontor.de/onlineshop/zigarren-cigarillos/cohiba-siglo-i"]
    assert [(i.key, i.name, i.price, i.available) for i in items] == [
        ("4217", "Cohiba Siglo II 25er Cabinet", "975,00 €", False),
        ("4259", "Cohiba SIGLO DE ORO - AÑO CHINO", "240,00 €", True),
    ]


def test_woo_brand_prefix():
    products = [{"id": 1, "name": "Siglo I", "permalink": "u", "is_in_stock": False, "variations": [],
                 "brands": [{"name": "Cohiba"}], "prices": {"price": "3400", "currency_minor_unit": 2}}]
    assert w.parse_zigarrentraum_api(products, [], brand_prefix=True)[0].name == "Cohiba Siglo I"
    assert w.parse_zigarrentraum_api(products, [])[0].name == "Siglo I"


def test_more_accessories():
    for n in ["Porzellanjar COHIBA (leer)", "MAXITUBO Cohiba Siglo VI - leer", 'Buch "El Habano Moderno"',
              "Habanos Polo-Shirt mit Brusttasche", "Die Welt der Habanos"]:
        assert w.is_accessory(mk("x", True, n)), n
    assert not w.is_accessory(mk("x", True, 'Set Cuba "Pinar del Rio" 4 Stück = Packung'))


def test_wanted_filter_all_shops():
    drop = ["H.Upmann Jar (Porzellantopf) (LEER)", "Habanos Jar Partagas", "Passatore Zigarrencutter gelb",
            "Zigarren Aschenbecher Habanos", "Hoyo de Monterrey Jar Humidor", "Lederetui Cohiba Behike 3er 2019",
            "VegaFina 1998 VF 52", "Maria Mancini Corona Classico"]
    keep = ["H Upmann Regalias, 5er Metalletui", "H. Upmann Noellas 25er Glass-Jar (LCDH)",
            "Bolivar Belicosos Finos 30 Aniversario Jar", "Cohiba Piramides Extra - Porzellan-Jar",
            "El Rey del Mundo Auktionshumidor Festival del Habano (Humidor mit 325 Zigarren)",
            "Trinidad Reyes"]
    for n in drop:
        assert not w.is_wanted(mk("x", True, n)), n
    for n in keep:
        assert w.is_wanted(mk("x", True, n)), n


def test_wishlist_matching_and_priority(tmp_path):
    f = tmp_path / "w.txt"
    f.write_text("# Kommentar\nPor Larranaga 35 Aniversario\nCohiba Behike 52  # Lieblingsformat\n", encoding="utf-8")
    wishes = w.load_wishes(f)
    assert [l for l, _ in wishes] == ["Por Larranaga 35 Aniversario", "Cohiba Behike 52"]
    assert w.wish_for(mk("a", True, "Por Larrañaga 35 ANIVERSARIO Edición Regional Exclusivo Alemania 2024"), wishes)
    assert w.wish_for(mk("b", True, "Cohiba Behike BHK 52"), wishes)
    assert not w.wish_for(mk("c", True, "Cohiba Behike 54"), wishes)
    names = {"zigarrentraum": "Zigarrentraum"}
    ev = [w.Event("wieder_da", "zigarrentraum", mk("x", True, "Por Larrañaga 35 Aniversario Edición Regional 2024", "1er")),
          w.Event("wieder_da", "zigarrentraum", mk("y", True, "Trinidad Reyes", "1er"))]
    title, msg, _, tags, prio = w.shop_message("zigarrentraum", ev, names, wishes)
    assert title == "⭐ Zigarrentraum: ⭐ 1 Wunsch, 1 wieder da"
    assert msg.startswith("⭐ Wunschliste\n• Por Larrañaga 35 Aniversario Edición Regional 2024: 1er 10,00 € (wieder da)")
    assert prio == 5 and "star" in tags
    _, _, _, _, prio2 = w.shop_message("zigarrentraum", ev[1:], names, wishes)
    assert prio2 == 4


def test_wish_prefix_negation_and_pack_numbers():
    wishes = [(l, []) for l in ["Montecristo Edmundo -Petit", "Montecristo No 1", "Upmann Conno A",
                                "Bolivar Royal Corona", "Saint Luis Rey Regios"]]
    hit = lambda n: w.wish_for(mk("x", True, n), wishes)
    assert hit("Montecristo Double Edmundos") == "Montecristo Edmundo -Petit"
    assert hit("Montecristo Petit Edmundo") is None
    assert hit("Montecristo No. 1 1'S") == "Montecristo No 1"
    assert hit("Montecristo No 2 Single 1'S") is None
    assert hit("H.Upmann Connossieur A (LCDH/HS)") == "Upmann Conno A"
    assert hit("H. Upmann Connoisseur B") is None
    assert hit("Bolivar Royal Coronas A/T") == "Bolivar Royal Corona"
    assert hit("Saint Luis Rey Edición Regional Belicosos") is None
    assert hit("Montecristo N°1") == "Montecristo No 1"


def test_pack_size_is_no_format_number():
    wishes = [("Montecristo No 1", [])]
    for pack in ("1 Stück", "1-stueck", "1 Stk.", "1er", "1'S"):
        assert w.wish_for(mk("x", True, "Montecristo No. 2", pack), wishes) is None, pack
        assert w.wish_for(mk("x", True, "Montecristo No. 1", pack), wishes), pack


def test_wish_number_before_word_zigarre():
    wishes = [("Montecristo No 4", []), ("Partagas Serie D No 4", [])]
    assert w.wish_for(mk("x", True, "Montecristo No. 4 Zigarre", ""), wishes) == "Montecristo No 4"
    assert w.wish_for(mk("x", True, "Partagas Serie D No. 4 Zigarre Tubo", ""), wishes) == "Partagas Serie D No 4"


def test_plausible_rejects_everything_suddenly_available():
    st = {}
    w.compare(ZT, st, [mk(str(n), n == 0) for n in range(80)], "t0")
    assert "plötzlich 79" in w.plausible(ZT, st, [mk(str(n), True) for n in range(80)])
    assert w.plausible(ZT, st, [mk(str(n), n < 21) for n in range(80)]) is None     # großer Wareneingang
    assert w.plausible(ZT, {}, [mk(str(n), True) for n in range(80)]) is None        # erster Lauf


def test_recheck_fast_shops_stops_before_next_half_hour(monkeypatch):
    from datetime import datetime, timedelta, timezone
    t = [datetime(2026, 10, 25, 12, 4, 30, tzinfo=timezone.utc)]
    calls = []
    monkeypatch.setattr(w, "run", lambda only=None, dry_run=False: calls.append((t[0].strftime("%H:%M"), tuple(only))))
    def sleep(sec):
        t[0] += timedelta(seconds=sec)
    passes = w.recheck_fast_shops(sleep=sleep, clock=lambda: t[0])
    assert [c[0] for c in calls] == ["12:05", "12:10", "12:15", "12:20", "12:25"]
    assert passes == 5 and "wolsdorff" in calls[0][1]
    assert set(w.FAST_SHOPS) <= {s.id for s in w.SHOPS}



def test_woo_small_pages_and_timeout(monkeypatch):
    """Pipe House: kleine Seiten, längeres Timeout, Blättern bis zur unvollen Seite."""
    monkeypatch.setattr(w, "PAUSE_BETWEEN_PAGES", 0)
    calls = []
    products = [{"id": n, "is_in_stock": False, "variations": []} for n in range(1, 61)]

    def fake_get_json(session, url, timeout=30):
        calls.append((url, timeout))
        assert "type=variation" not in url
        page = int(url.split("&page=")[1].split("&")[0])
        assert "per_page=25" in url
        return products[(page - 1) * 25:page * 25], {"X-WP-Total": "1"}

    monkeypatch.setattr(w, "get_json", fake_get_json)
    monkeypatch.setattr(w, "parse_zigarrentraum_api", lambda p, v, b: p)
    got = w.fetch_woo(None, "https://shop.example", "1", trust_total=False, per_page=25, timeout=90)
    assert len(got) == 60
    assert len(calls) == 3 and all(t == 90 for _, t in calls)


def test_tabakkontor_skips_single_broken_subpage(monkeypatch):
    start = "https://tabak-kontor.de/onlineshop/zigarren-cigarillos/cuba"
    broken = "https://tabak-kontor.de/onlineshop/zigarren-cigarillos/vegas-robaina"
    ok = "https://tabak-kontor.de/onlineshop/zigarren-cigarillos/cohiba"
    monkeypatch.setattr(w.time, "sleep", lambda s: None)

    def fake_get(session, url, allow_404=False):
        if url == broken:
            raise w.FetchError(f"{url}: HTTP 522")
        return url

    def fake_parse(html, base):
        if html == start:
            return [], [broken, ok]
        return [w.Item(f"k{n}", f"Cohiba {n}", "", "", f"{ok}-{n}", True) for n in range(60)], []

    monkeypatch.setattr(w, "get", fake_get)
    monkeypatch.setattr(w, "parse_virtuemart", fake_parse)
    items = w.fetch_tabakkontor(None)
    assert len(items) == 60
    assert w.SKIPPED_PAGES["tabakkontor"] == [broken]


def test_tabakkontor_fails_when_start_page_broken(monkeypatch):
    monkeypatch.setattr(w.time, "sleep", lambda s: None)

    def fake_get(session, url, allow_404=False):
        raise w.FetchError(f"{url}: HTTP 522")

    monkeypatch.setattr(w, "get", fake_get)
    with pytest.raises(w.FetchError):
        w.fetch_tabakkontor(None)


def test_carry_over_keeps_last_state_of_skipped_page():
    skipped = "https://tabak-kontor.de/onlineshop/zigarren-cigarillos/vegas-robaina"
    state = {"items": {
        "183": {"name": "Vegas Robaina Unicos", "url": skipped + "-unicos", "available": True},
        "9": {"name": "Cohiba Siglo I", "url": "https://tabak-kontor.de/x/cohiba", "available": True},
    }}
    kept = w.carry_over(state, [], [skipped])
    assert [(i.key, i.available) for i in kept] == [("183", True)]
    assert w.carry_over(state, [], []) == []
