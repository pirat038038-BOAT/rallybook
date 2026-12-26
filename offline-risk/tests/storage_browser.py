"""Storage regression with original forms, real loopback HTTP and a temporary SQLite database."""
import csv
import io
import json
import os
import sqlite3
from contextlib import closing
from copy import deepcopy

from playwright.sync_api import sync_playwright, expect
from browser import serve

PAGES = {
    "portfolio": ("capital-multi-portfolio.html", "#file"),
    "fx": ("capital-multi-currency.html", "#file"),
    "ledger": ("capital-ledger.html", "#restoreFile"),
    "risks": ("risk-improvement.html", "#json"),
}


def open_register(context, host, key):
    page = context.new_page()
    response = page.goto(host + "/" + PAGES[key][0])
    assert response.status == 200
    ready(page)
    return page


def ready(page):
    page.wait_for_function("window.rbLoaded === true")
    expect(page.locator("#rbSave")).to_be_enabled()


def snapshot(page, key, *, previous=False):
    response = page.request.get("/local/" + key + ("/previous" if previous else ""))
    assert response.status == 200
    return response.json()


def writing(response):
    return response.request.method == "PUT" and "/local/" in response.url


def load_file(page, selector, name, body):
    mime = "text/csv" if name.endswith(".csv") else "application/json"
    page.locator(selector).set_input_files({"name": name, "mimeType": mime, "buffer": body})


def json_backup(download):
    assert download.suggested_filename.endswith(".json")
    return json.loads(download.path().read_bytes())


def edit(page, key, number):
    """Only UI events change data. No state assignments or synthetic API writes."""
    if key == "ledger":
        page.fill("#monthly", str(100 + number))
        page.click("#apply")
    elif key == "risks":
        field = page.locator("#phaseRows textarea").first
        field.fill(f"Synthetic evidence {number}")
        field.press("Tab")
    else:
        code = "AC" if key == "portfolio" else "FX"
        page.fill("#a_id", f"{code}-UAT{number}")
        page.fill("#a_name", f"Synthetic account {number}")
        page.fill("#a_initial", "100.25")
        if key == "fx":
            page.select_option("#a_currency", "USD")
        page.click("#accountForm button[type=submit]")


def assert_state(data, key, number):
    assert data["version"] == 1
    if key == "ledger":
        assert data["config"]["monthly"] == 100 * (100 + number)
    elif key == "risks":
        assert len(data["phases"]) == 15
        assert data["phases"][0]["evidence"] == f"Synthetic evidence {number}"
    else:
        row = data["accounts"][-1]
        assert row["name"] == f"Synthetic account {number}"
        assert row["initial"] == 10025
        if key == "fx":
            assert row["currency"] == "USD"


def assert_view(page, key, number):
    if key == "ledger":
        expect(page.locator("#monthly")).to_have_value(str(100 + number))
    elif key == "risks":
        expect(page.locator("#phaseRows textarea").first).to_have_value(f"Synthetic evidence {number}")
    else:
        expect(page.locator("#accountRows")).to_contain_text(f"Synthetic account {number}")


def confirm_replace(page, before):
    expect(page.locator("#rbReview")).to_be_visible()
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_download() as file, page.expect_response(writing) as response:
        page.click("#rbApply")
    assert response.value.status == 200
    expect(page.locator("#rbReview")).to_be_hidden()
    assert json_backup(file.value) == before
    ready(page)


def exercise_register(context, host, key):
    page = open_register(context, host, key)
    page.wait_for_load_state("networkidle")
    assert snapshot(page, key)["revision"] == 0, "defaults must not be persisted on open"
    with page.expect_response(writing) as automatic:
        edit(page, key, 1)
    assert automatic.value.status == 200
    ready(page)
    first = snapshot(page, key)
    assert first["revision"] == 1 and not first["previous"]
    assert_state(first["data"], key, 1)
    page.reload()
    ready(page)
    assert_view(page, key, 1)

    stale = open_register(context, host, key)
    with page.expect_response(writing) as manual:
        edit(page, key, 2)
        page.click("#rbSave")
    assert manual.value.status == 200
    ready(page)
    second = snapshot(page, key)
    assert second["revision"] == 2 and second["previous"]
    assert_state(second["data"], key, 2)
    assert snapshot(page, key, previous=True)["data"] == first["data"]
    with page.expect_download() as saved:
        page.click("#rbBackup")
    assert json_backup(saved.value) == second["data"]

    # Allow the stale tab to edit, but never overwrite a newer valid version.
    with stale.expect_response(writing) as conflict:
        edit(stale, key, 3)
    assert conflict.value.status == 409
    expect(stale.locator("#rbStatus")).to_contain_text("อีกแท็บ")
    expect(stale.locator("#rbSave")).to_be_disabled()
    assert_view(stale, key, 3)
    assert snapshot(stale, key) == second
    stale.once("dialog", lambda dialog: dialog.accept())
    with stale.expect_download() as recovery:
        stale.click("#rbReload")
    assert_state(json_backup(recovery.value), key, 3)
    ready(stale)
    assert_view(stale, key, 2)
    stale.close()

    page.click("#rbOptions summary")
    page.click("#rbPrevious")
    expect(page.locator("#rbReview")).to_be_visible()
    page.click("#rbCancel")
    assert snapshot(page, key) == second
    page.click("#rbPrevious")
    confirm_replace(page, second["data"])
    rolled_back = snapshot(page, key)
    assert rolled_back["revision"] == 3 and rolled_back["data"] == first["data"]
    assert_view(page, key, 1)

    # Invalid imports must not even reach replacement confirmation.
    bad = deepcopy(second["data"])
    if key in ("portfolio", "fx"):
        bad["accounts"].append(bad["accounts"][0])
    elif key == "ledger":
        bad["config"]["duration"] = 0
    else:
        bad["phases"][0]["progress"] = 101
    picker = PAGES[key][1]
    load_file(page, picker, "invalid.json", json.dumps(bad).encode())
    page.click("#restore")
    expect(page.locator("#rbStatus")).to_contain_text("นำเข้าไม่ได้")
    expect(page.locator("#rbReview")).to_be_hidden()
    assert snapshot(page, key) == rolled_back

    load_file(page, picker, "valid.json", saved.value.path().read_bytes())
    page.click("#restore")
    expect(page.locator("#rbReview")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#rbReview")).to_be_hidden()
    assert snapshot(page, key) == rolled_back
    load_file(page, "#rbFile", "validated.json", saved.value.path().read_bytes())
    page.click("#rbPreview")
    confirm_replace(page, first["data"])
    page.reload()
    ready(page)
    final = snapshot(page, key)
    assert final["revision"] == 4 and final["data"] == second["data"]
    assert_view(page, key, 2)
    page.close()
    print("PASS", key, "autosave, explicit save, reload, conflict, previous and JSON restore", flush=True)


def exercise_csv(context, host):
    page = open_register(context, host, "portfolio")
    before = snapshot(page, "portfolio")
    page.click("#rbCsvPanel summary")
    with page.expect_download() as template:
        page.click("#rbCsvTemplate")
    header = next(csv.reader(io.StringIO(template.value.path().read_text(encoding="utf-8-sig"))))
    assert header == ["id", "date", "type", "source_account", "destination_account",
                      "amount_THB", "fee_THB", "ledger", "note"]
    day = max(row["start"] for row in before["data"]["accounts"])
    incoming = ["1", day, "in", "AC-UAT1", "", "10.50", "0", "real", 'ทดสอบ, "CSV"']
    outgoing = ["2", day, "out", "AC-UAT1", "", "4.25", "0.05", "real", "Synthetic"]
    transfer = ["3", day, "transfer", "AC-UAT1", "AC-UAT2", "1.50", "0.25", "real", ""]
    valid = [header, incoming, outgoing, transfer]

    def preview(rows):
        buf = io.StringIO()
        csv.writer(buf).writerows(rows)
        load_file(page, "#rbCsvFile", "transactions.csv", buf.getvalue().encode("utf-8-sig"))
        page.click("#rbCsvPreview")

    preview(valid)
    expect(page.locator("#rbCsvDialog")).to_be_visible()
    expect(page.locator("#rbCsvSummary")).to_contain_text("206.45")
    page.click("#rbCsvCancel")
    expect(page.locator("#rbCsvDialog")).to_be_hidden()
    assert snapshot(page, "portfolio") == before

    for malformed in [
        [["wrong", *header[1:]], incoming],
        [header, incoming, incoming],
        [header, incoming, ["2", "2025-02-29", *outgoing[2:]]],
        [header, incoming, [*outgoing[:5], "99999", *outgoing[6:]]],
        [header, incoming, [*outgoing[:5], "-1", *outgoing[6:]]],
    ]:
        preview(malformed)
        expect(page.locator("#rbCsvStatus.rbc-error")).to_be_visible()
        expect(page.locator("#rbCsvDialog")).to_be_hidden()
        assert snapshot(page, "portfolio") == before
        expect(page.locator("#transactionRows tr")).to_have_count(0)

    preview(valid)
    with page.expect_download() as saved, page.expect_response(writing) as imported:
        page.click("#rbCsvConfirm")
    assert imported.value.status == 200
    assert json_backup(saved.value) == before["data"]
    expect(page.locator("#rbCsvDialog")).to_be_hidden()
    page.reload()
    ready(page)
    latest = snapshot(page, "portfolio")
    assert latest["revision"] == before["revision"] + 1
    assert snapshot(page, "portfolio", previous=True)["data"] == before["data"]
    rows = latest["data"]["transactions"]
    assert [row["amount"] for row in rows] == [1050, 425, 150]
    assert [row["fee"] for row in rows] == [0, 5, 25]
    assert rows[0]["note"] == incoming[-1]
    assert latest["data"]["nextId"] == 4
    for kind, display in [("balance", "206.45"), ("in", "10.50"), ("out", "4.25"),
                          ("transfer", "1.50"), ("fee", "0.30")]:
        expect(page.locator("#real_" + kind)).to_have_text(display)

    # A valid preview must roll back in the editor if a different tab wins
    # the revision while the user is considering the import.
    page.click("#rbCsvPanel summary")
    preview([header, ["4", *incoming[1:]]])
    expect(page.locator("#rbCsvDialog")).to_be_visible()
    writer = open_register(context, host, "portfolio")
    with writer.expect_response(writing) as winner:
        edit(writer, "portfolio", 4)
    assert winner.value.status == 200
    ready(writer)
    won = snapshot(writer, "portfolio")
    writer.close()
    with page.expect_response(writing) as conflict:
        page.click("#rbCsvConfirm")
    assert conflict.value.status == 409
    expect(page.locator("#rbCsvDialog")).to_be_hidden()
    expect(page.locator("#rbCsvStatus.rbc-error")).to_be_visible()
    assert page.evaluate("mpState") == latest["data"], "staged rows must be removed"
    assert snapshot(page, "portfolio") == won
    page.close()
    print("PASS CSV template, preview, cancel, malformed inputs, balanced transfer and rollback", flush=True)


def exercise_backup(context, host):
    page = context.new_page()
    page.goto(host + "/dashboard.html")
    with page.expect_download() as downloaded:
        page.locator('a[href="/local/backup"]').click()
    path = downloaded.value.path()
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1
        for key in PAGES:
            rows = db.execute("SELECT revision,payload FROM snapshots WHERE name=? ORDER BY revision DESC",
                              (key,)).fetchall()
            assert len(rows) == 2
            for (revision, raw), previous in zip(rows, (False, True)):
                current = snapshot(page, key, previous=previous)
                assert revision == current["revision"] and json.loads(raw) == current["data"]
    page.close()
    print("PASS local SQLite download, integrity and both versions of all four registers", flush=True)


def main():
    with serve() as host, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        context = browser.new_context(base_url=host, accept_downloads=True, service_workers="block")
        context.set_default_timeout(12000)
        external, errors = [], []

        def fence(route):
            if route.request.url.startswith(host + "/"):
                route.continue_()
            else:
                external.append(True)
                route.abort()

        context.route("**/*", fence)
        context.on("page", lambda page: page.on("pageerror", lambda error: errors.append(error.name)))
        try:
            for key in PAGES:
                exercise_register(context, host, key)
            exercise_csv(context, host)
            exercise_backup(context, host)
            assert not errors and not external, (errors, len(external))
            print("PASS no page errors or external network requests")
        finally:
            context.close()
            browser.close()


if __name__ == "__main__":
    main()
