import csv
import sys

import pytest
from PIL import Image

import receipts
from receipts import Item, Receipt, add_row, already_saved, prepare, problems, totals


def receipt(**changes):
    data = dict(shop="Corner Shop", date="2026-01-05", currency="PKR", tax="30", tip="0", discount="0", total="330",
                items=[Item(name="Bread", amount="100"), Item(name="Milk", amount="200")])
    return Receipt(**{**data, **changes})


def test_sums_with_tax_added_included_or_discounted():
    assert problems(receipt()) == []
    assert problems(receipt(total="300")) == []
    assert problems(receipt(discount="-50", total="280")) == []


def test_misread_numbers_and_missing_details_are_flagged():
    assert "total says 380" in problems(receipt(total="380"))[0]
    assert problems(receipt(shop=" ", date="yesterday")) == ["shop name not found", "date not found"]
    assert problems(receipt(date="2999-01-01")) == ["the date is in the future"]


def test_rows_are_added_and_formulas_are_disarmed(tmp_path):
    path = tmp_path / "e.csv"
    add_row(path, receipt(shop="=HYPERLINK(1)"), "a.jpg", [])
    add_row(path, receipt(), "b.jpg", ["x"])
    rows = list(csv.DictReader(path.open(encoding="utf-8-sig")))
    assert [r["check"] for r in rows] == ["ok", "x"] and rows[0]["shop"] == "'=HYPERLINK(1)"


def test_photo_is_prepared_or_refused(tmp_path):
    Image.new("RGB", (3000, 100)).save(tmp_path / "a.png")
    assert prepare(tmp_path / "a.png").startswith("data:image/jpeg;base64,")
    (tmp_path / "b.jpg").write_text("no")
    with pytest.raises(ValueError):
        prepare(tmp_path / "b.jpg")


def test_the_same_receipt_twice_is_noticed(tmp_path):
    path = tmp_path / "e.csv"
    assert not already_saved(path, receipt())
    add_row(path, receipt(), "a.jpg", [])
    assert already_saved(path, receipt(shop="CORNER SHOP", total="330.00"))
    assert not already_saved(path, receipt(total="331"))
    assert not already_saved(path, receipt(date="2026-01-06"))


def test_totals_by_month_and_currency(tmp_path):
    path = tmp_path / "e.csv"
    with pytest.raises(ValueError, match="Read a receipt first"):
        totals(path)
    for changes in ({}, {"total": "0.10", "currency": "pkr"}, {"currency": "USD"}, {"date": "2026-02-01"}, {"date": ""}):
        add_row(path, receipt(**changes), "a.jpg", [])
    assert {k: str(v) for k, v in totals(path).items()} == {
        ("2026-01", "PKR"): "330.10", ("2026-01", "USD"): "330", ("2026-02", "PKR"): "330", ("no date", "PKR"): "330"}


def test_one_bad_photo_does_not_stop_the_others(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    Image.new("RGB", (50, 50)).save("good.png")
    (tmp_path / "bad.jpg").write_text("no")
    monkeypatch.setattr(receipts, "ask_json", lambda *a: receipt())
    monkeypatch.setattr(sys, "argv", ["receipts.py", "bad.jpg", "missing.jpg", "good.png"])
    with pytest.raises(SystemExit, match="2 file"):
        receipts.main()
    assert "good.png: Corner Shop, 330 PKR  ok" in capsys.readouterr().out
    assert len(list(csv.DictReader(open("expenses.csv", encoding="utf-8-sig")))) == 1


def test_excel_can_show_urdu_shop_names(tmp_path):
    path = tmp_path / "e.csv"
    add_row(path, receipt(shop="\u0628\u06cc\u06a9\u0631\u06cc"), "a.jpg", [])
    add_row(path, receipt(), "b.jpg", [])
    data = path.read_bytes()
    assert data.startswith(b"\xef\xbb\xbf") and data.count(b"\xef\xbb\xbf") == 1
    assert already_saved(path, receipt(shop="\u0628\u06cc\u06a9\u0631\u06cc"))


def test_totals_by_shop(tmp_path):
    path = tmp_path / "e.csv"
    for changes in ({}, {"shop": "corner  shop"}, {"shop": "Big Mart", "total": "900"}, {"currency": "USD"}, {"shop": ""}):
        add_row(path, receipt(**changes), "a.jpg", [])
    assert [(name, str(total)) for name, total in receipts.shop_totals(path)] == [
        (("Big Mart", "PKR"), "900"), (("Corner Shop", "PKR"), "660"), (("no shop name", "PKR"), "330"), (("Corner Shop", "USD"), "330")]


def test_rows_with_warnings_are_listed(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    add_row(receipts.EXPENSES, receipt(), "good.jpg", [])
    add_row(receipts.EXPENSES, receipt(shop="Big Mart"), "bad.jpg", ["date not found"])
    monkeypatch.setattr("sys.argv", ["receipts.py", "--check"])
    receipts.main()
    assert capsys.readouterr().out == "line 3: Big Mart, 330 PKR (bad.jpg)\n  date not found\n1 row(s) to check.\n"


def test_the_example_receipt_adds_up():
    assert receipts.prepare(str(receipts.Path(receipts.__file__).with_name("example") / "receipt.png")).startswith("data:image/")
    items = [{"name": n, "amount": a} for n, a in (("Milk", "320"), ("Bread", "180"), ("Eggs", "390"), ("Tea", "610"))]
    assert receipts.problems(receipt(items=items, tax="75", total="1575", date="2026-03-14")) == []


def test_shop_totals_for_one_month(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    add_row(receipts.EXPENSES, receipt(date="2026-03-02"), "a.jpg", [])
    add_row(receipts.EXPENSES, receipt(shop="Big Mart", date="2026-04-02"), "b.jpg", [])
    monkeypatch.setattr("sys.argv", ["receipts.py", "--total", "shop", "2026-03"])
    receipts.main()
    out = capsys.readouterr().out
    assert "Corner Shop" in out and "Big Mart" not in out
    monkeypatch.setattr("sys.argv", ["receipts.py", "--total", "shop", "March"])
    with pytest.raises(ValueError, match="like 2026-03"):
        receipts.main()


def test_a_folder_stands_for_its_photos(tmp_path):
    (tmp_path / "empty").mkdir()
    for name in ("b.PNG", "a.jpg", "notes.txt"):
        (tmp_path / name).write_text("x")
    assert receipts.photos([str(tmp_path), "other.jpg"]) == [str(tmp_path / "a.jpg"), str(tmp_path / "b.PNG"), "other.jpg"]
    with pytest.raises(ValueError, match="no photos"):
        receipts.photos([str(tmp_path / "empty")])


def test_photos_that_were_read_are_skipped(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(receipts, "EXPENSES", tmp_path / "e.csv")
    monkeypatch.setattr(receipts, "prepare", lambda photo: "data")
    asked = []
    monkeypatch.setattr(receipts, "ask_json", lambda *a: asked.append(1) or receipt())
    for name in ("a.jpg", "b.jpg"):
        (tmp_path / name).write_text("x")
        monkeypatch.setattr(sys, "argv", ["receipts.py", str(tmp_path), "--new"])
        receipts.main()
    assert len(asked) == 2 and "0 new" not in capsys.readouterr().out
    receipts.main()
    assert len(asked) == 2 and "0 new photo(s)." in capsys.readouterr().out


def test_clear_currency_signs_become_codes(tmp_path):
    codes = [receipts.currency_code(c) for c in ("€", " eur ", "£", "$", "Rs.", "pkr", "")]
    assert codes == ["EUR", "EUR", "GBP", "$", "RS", "PKR", ""]
    add_row(tmp_path / "e.csv", receipt(currency="€"), "a.jpg", [])
    assert list(totals(tmp_path / "e.csv")) == [("2026-01", "EUR")]


def test_biggest_receipts_for_each_currency(tmp_path):
    path = tmp_path / "e.csv"
    for total, currency in (("5", "PKR"), ("900", "PKR"), ("70", "PKR"), ("3", "EUR")):
        add_row(path, receipt(total=total, currency=currency), "a.jpg", [])
    assert [(r["currency"], r["total"]) for r in receipts.biggest(path, 2)] == [("EUR", "3"), ("PKR", "900"), ("PKR", "70")]


def test_a_very_old_date_is_flagged():
    from datetime import date, timedelta
    days_ago = lambda n: (date.today() - timedelta(days=n)).isoformat()
    assert problems(receipt(date=days_ago(3650))) == ["the date is more than two years ago"]
    assert problems(receipt(date=days_ago(700))) == []


def test_totals_corrected_by_hand(tmp_path):
    path = tmp_path / "e.csv"
    path.write_text('date,shop,currency,total,tax,items,check,photo\n2026-03-01,A,PKR,"1,200",0,x,ok,p\n', encoding="utf-8")
    assert totals(path) == {("2026-03", "PKR"): 1200}
    path.write_text(path.read_text(encoding="utf-8").replace("1,200", "12oo"), encoding="utf-8")
    with pytest.raises(ValueError, match="12oo"):
        totals(path)


def test_totals_by_year(tmp_path):
    path = tmp_path / "e.csv"
    for day in ("2025-12-31", "2026-01-05", "2026-02-05"):
        add_row(path, receipt(date=day), "a.jpg", [])
    assert totals(path, year=True) == {("2025", "PKR"): 330, ("2026", "PKR"): 660}
