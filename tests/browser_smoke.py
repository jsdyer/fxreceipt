"""Deterministic receipt flows and mobile layout at a project subpath (CI)."""
from datetime import date, datetime, time, timedelta, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import os
import shutil
import tempfile
import threading
from playwright.sync_api import expect, sync_playwright
ROOT = Path(__file__).resolve().parents[1]
class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args): pass

def check_slow_bank(browser, url):
    page = browser.new_page(viewport={"width":390,"height":844})
    snapshot = json.loads((ROOT / "dist/boc-snapshot.json").read_text())
    last = snapshot["rows"][-1]
    as_of = date.fromisoformat(last["date"]) + timedelta(days=1)
    page.clock.set_fixed_time(datetime.combine(as_of,time(18),timezone.utc))
    pending_live, pending_saved = [], []

    def next_route(queue):
        # A request event can precede its interception callback.
        for _ in range(100):
            if queue:
                return queue.pop(0)
            page.wait_for_timeout(20)
        raise AssertionError("Expected an intercepted Bank or snapshot request")

    page.route("https://www.bankofcanada.ca/valet/**", lambda route: pending_live.append(route))
    page.route("**/boc-snapshot.json", lambda route: pending_saved.append(route))
    page.route("https://api.frankfurter.dev/**", lambda route: route.abort())
    with page.expect_request("**/boc-snapshot.json"), page.expect_request("https://www.bankofcanada.ca/valet/**"):
        page.goto(url,wait_until="domcontentloaded")
    total, detail = page.locator("#quick-total"), page.locator("#quick-detail")
    expect(total).to_contain_text(f"{100 * last['USD']:,.2f}")
    expect(detail).to_contain_text(last["date"])
    next_route(pending_saved).fulfill(json=snapshot)
    expect(detail).to_contain_text("Checking for a live rate")
    page.locator("#quick-amount").fill("200")
    expect(total).to_contain_text(f"{200 * last['USD']:,.2f}")
    page.locator("#quick-transfer").click()
    expect(page.locator("#amount")).to_have_value("200")
    next_route(pending_live).abort()
    expect(detail).to_contain_text("Live rate unavailable")
    expect(total).to_contain_text(f"{200 * last['USD']:,.2f}")

    # A live result that wins the race must survive a later local snapshot.
    with page.expect_request("**/boc-snapshot.json"), page.expect_request("https://www.bankofcanada.ca/valet/**"):
        page.locator("#quick-date").fill(last["date"])
    observation = {"d":last["date"], "FXUSDCAD":{"v":"1.50"}}
    next_route(pending_live).fulfill(json={"observations":[observation]})
    expect(total).to_contain_text("300.00")
    with page.expect_response("**/boc-snapshot.json"):
        next_route(pending_saved).fulfill(json=snapshot)
    expect(detail).not_to_contain_text("Saved edition")
    expect(total).to_contain_text("300.00")

    # Change dates while both older requests are outstanding.
    with page.expect_request("**/boc-snapshot.json"), page.expect_request("https://www.bankofcanada.ca/valet/**"):
        page.locator("#quick-date").fill(as_of.isoformat())
    with page.expect_request("**/boc-snapshot.json"), page.expect_request("https://www.bankofcanada.ca/valet/**"):
        page.locator("#quick-date").fill("2010-01-01")
    next_route(pending_saved).fulfill(json=snapshot)
    next_route(pending_live).fulfill(json={"observations":[observation]})
    next_route(pending_saved).fulfill(json=snapshot)
    next_route(pending_live).abort()
    expect(detail).to_contain_text("no observations in this date range")
    expect(total).to_have_text("—")
    expect(page.locator("#quick-transfer")).to_be_disabled()
    page.close()


def check_inspector(browser, url):
    page = browser.new_page(viewport={"width":320, "height":820})
    page.clock.set_fixed_time(datetime(2026, 1, 9, 18, tzinfo=timezone.utc))
    calls = []

    def bank(route):
        calls.append(route.request.url)
        rows = [{"d":f"2026-01-0{day}", "FXUSDCAD":{"v":rate}}
                for day,rate in enumerate(["1.4","1.2","1.6","1.3"], start=5)]
        route.fulfill(json={"observations":rows})

    page.route("https://www.bankofcanada.ca/valet/**", bank)
    page.route("https://api.frankfurter.dev/**", lambda route:route.abort())
    page.route("**/boc-snapshot.json", lambda route:route.abort())
    page.goto(url)
    total = page.locator("#quick-total")
    slider = page.locator("#reading")
    observation = page.locator("#reading-value")
    expect(total).to_contain_text("130.00")
    expect(slider).to_have_value("3")
    page.locator("#lowest").click()
    expect(observation).to_contain_text("2026-01-06")
    page.locator("#quick-amount").fill("275.50")
    expect(observation).to_contain_text("330.60")
    expect(total).to_contain_text("358.15")
    slider.press("ArrowRight")
    expect(page.locator("#highest")).to_have_attribute("aria-pressed","true")
    page.locator("#last").click()
    expect(slider).to_have_value("3")
    page.locator("#highest").click()
    expect(observation).to_contain_text("440.80")
    expect(page.locator("#quick-date")).to_have_value("2026-01-09")
    assert len(calls) == 1
    page.locator("#apply-day").click()
    expect(page.locator("#quick-date")).to_have_value("2026-01-07")
    expect(total).to_contain_text("440.80")
    assert len(calls) == 2 and all("275.50" not in u for u in calls)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("#quick-transfer").click()
    expect(page.locator("#date")).to_have_value("2026-01-07")
    page.locator("#charged").fill("450")
    page.locator("#calculate").click()
    expect(page.locator("#difference")).to_contain_text("9.20")
    page.locator("#quick-amount").fill("100")
    page.locator("#quick-transfer").click()
    expect(page.locator("#result")).to_be_hidden()
    page.locator("#quick-date").fill("2026-01-05")
    expect(total).to_contain_text("140.00")
    expect(slider).to_be_disabled()
    expect(page.locator("#curve-fill")).to_have_attribute("points","")
    page.close()


def check_baht(browser, url):
    now = datetime(2026, 12, 16, 16, tzinfo=timezone.utc)
    stamp = '2026-12-16T12:23:00Z'
    rates = [dict(date=f'2026-12-{i:02d}', currency=code, buy='24.4' if i > 4 else '24', sell='25')
             for i in range(1, 16) for code in ['CAD','EUR','USD']]
    source = dict(status='ok', checkedAt=stamp, lastSuccessAt=stamp,
                  sample=dict(through='2026-12-15', observations=rates))
    for width in [320,1280]:
        page = browser.new_page(viewport={'width':width, 'height':850})
        page.clock.set_fixed_time(now)
        external = []
        page.on('request', lambda req: external.append(req.url) if req.url.startswith('https:') else None)
        page.route('**/fxreceipt/baht.json', lambda route: route.fulfill(json=source))
        page.goto(url)
        expect(page.locator('#baht')).to_have_text('24,400.00 THB')
        assert page.locator('#download').evaluate('el=>new URL(el.href).pathname') == '/fxreceipt/baht.json'
        expect(page.locator('#cost')).to_contain_text('24.00 CAD (2.40%)')
        page.select_option('#currency','USD')
        page.fill('#amount','100')
        expect(page.locator('#back')).to_have_text('97.60 USD')
        page.select_option('#day','2026-12-03')
        expect(page.locator('#back')).to_have_text('96.00 USD')
        expect(page.locator('#pick')).to_have_value('2')
        page.press('#pick','End')
        expect(page.locator('#day')).to_have_value('2026-12-15')
        page.click('summary')
        expect(page.locator('#history tr')).to_have_count(15)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.fill('#amount','-1')
        expect(page.locator('#invalid')).to_be_visible()
        expect(page.locator('#valid')).to_be_hidden()
        assert not external
        page.close()
    page = browser.new_page()
    page.clock.set_fixed_time(now)
    source.update(status='rejected', checkedAt='2026-12-16T15:00:00Z')
    page.route('**/fxreceipt/baht.json', lambda route: route.fulfill(json=source))
    page.goto(url)
    expect(page.locator('#status.warn')).to_contain_text('previous sample')
    expect(page.locator('#calculator')).to_be_visible()
    source.update(sample=None,lastSuccessAt=None)
    page.reload()
    expect(page.locator('#status.warn')).to_contain_text('No previous sample')
    expect(page.locator('#calculator')).to_be_hidden()
    page.unroute('**/fxreceipt/baht.json')
    page.route('**/fxreceipt/baht.json',lambda route:route.fulfill(status=503))
    page.reload()
    expect(page.locator('#status.warn')).to_contain_text('could not be loaded')
    expect(page.locator('#calculator')).to_be_hidden()
    page.close()


def main():
    screenshots = ROOT / "browser-checks"
    screenshots.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        shutil.copytree(ROOT / "dist", Path(temporary) / "fxreceipt")
        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=temporary))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
                check_inspector(browser, f"http://127.0.0.1:{server.server_port}/fxreceipt/")
                check_baht(browser, f"http://127.0.0.1:{server.server_port}/fxreceipt/baht/")
                check_slow_bank(browser, f"http://127.0.0.1:{server.server_port}/fxreceipt/usd-to-cad/")
                page = browser.new_page(viewport={"width":1280,"height":1000})
                page.clock.set_fixed_time(datetime(2026,1,5,18,tzinfo=timezone.utc))
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                def rate_response(route):
                    if "/currencies" in route.request.url:
                        data = [{"iso_code":code,"name":name,"type":"currency"} for code,name in [("USD","US Dollar"),("CAD","Canadian Dollar"),("EUR","Euro")]]
                    else:
                        assert "amount" not in route.request.url
                        assert "charged" not in route.request.url
                        data = [{"base":"USD","quote":"CAD","date":"2026-01-02","rate":1.425,"providers":[{"key":"TEST","date":"2026-01-02","rate":1.425}]}]
                    route.fulfill(status=200,content_type="application/json",body=json.dumps(data),headers={"Access-Control-Allow-Origin":"*"})
                page.route("https://api.frankfurter.dev/**", rate_response)
                def boc(route):
                    assert "amount" not in route.request.url
                    route.fulfill(json={"observations":[{"d":"2026-01-02","FXUSDCAD":{"v":"1.5"},"FXINRCAD":{"v":"0.02"},"FXEURCAD":{"v":"1.6"},"FXJPYCAD":{"v":"0.01"}}]})
                page.route("https://www.bankofcanada.ca/valet/**", boc)
                page.goto(f"http://127.0.0.1:{server.server_port}/fxreceipt/cad-to-inr/")
                page.wait_for_function("document.getElementById('quick-total').textContent.includes('5,000')")
                assert page.locator("#quick-base").input_value() == "CAD"
                assert page.locator("#quick-quote").input_value() == "INR"
                page.locator("#quick-transfer").click()
                assert page.locator("#base").input_value() == "CAD"
                assert page.locator("#mode").input_value() == "boc"
                page.locator("#charged").fill("5100")
                page.locator("#calculate").click()
                page.locator("#result").wait_for(state="visible")
                assert page.locator("#r-rate").inner_text() == "50"
                assert "Bank of Canada" in page.locator("#r-source").inner_text()
                page.goto(f"http://127.0.0.1:{server.server_port}/fxreceipt/")
                page.set_viewport_size({"width":320,"height":740})
                page.locator("#quick-base").select_option("EUR")
                page.locator("#quick-quote").select_option("JPY")
                expect(page.locator("#quick-total")).to_contain_text("16,000")
                expect(page.locator("#quick-detail")).to_contain_text("both CAD rates")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.locator("#quick-quote").select_option("VND")
                expect(page.locator("#quick-detail")).to_contain_text("2019-12-31")
                expect(page.locator("#quick-transfer")).to_be_disabled()
                page.locator("#quick-quote").select_option("JPY")
                page.locator("#quick-date").fill("")
                expect(page.locator("#quick-transfer")).to_be_disabled()
                page.set_viewport_size({"width":1280,"height":1000})
                page.wait_for_function("document.getElementById('currencies').options.length === 3")
                page.locator("#amount").fill("100")
                page.locator("#charged").fill("146.25")
                page.locator("#date").fill("2026-01-03")
                page.locator("#calculate").click()
                page.locator("#result").wait_for(state="visible")
                assert "3.75" in page.locator("#difference").inner_text()
                assert "2026-01-02" in page.locator("#r-date").inner_text()
                assert "2026-01-03" in page.locator("#date-note").inner_text() and "2026-01-02" in page.locator("#date-note").inner_text()
                with page.expect_download() as saved:
                    page.locator("#save-json").click()
                data = json.loads(Path(saved.value.path()).read_text())
                assert data["calculation"]["difference"] == 3.75
                page.locator("#amount").fill("200")
                assert page.locator("#result").is_hidden()
                page.locator("#import").set_input_files({"name":"receipt.json","mimeType":"application/json","buffer":json.dumps(data).encode()})
                page.locator("#result").wait_for(state="visible")
                assert page.locator("#amount").input_value() == "100"
                page.locator("#mode").select_option("manual")
                page.locator("#manual-rate").fill("1.425")
                page.locator("#manual-date").fill("2026-01-02")
                page.locator("#manual-source").fill('<img src=x onerror="alert(1)">')
                page.locator("#calculate").click()
                assert page.locator("#result").is_visible()
                assert page.locator("img").count() == 0
                assert '<img' in page.locator("#r-source").inner_text()
                page.locator("#manual-source").fill("User-entered comparison reference")
                page.locator("#calculate").click()
                page.screenshot(path=str(screenshots / "desktop.png"),full_page=True)
                page.set_viewport_size({"width":390,"height":844})
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                page.screenshot(path=str(screenshots / "mobile.png"),full_page=True)
                page.locator("#clear").click()
                assert page.locator("#result").is_hidden()
                assert page.locator("#amount").input_value() == ""
                annual = f"http://127.0.0.1:{server.server_port}/fxreceipt/annual-rates/"
                page.goto(annual+"?year=2025&currency=USD")
                assert "139.78" in page.locator("#annual-total").inner_text()
                assert "1.3978 CAD" in page.locator("#annual-detail").inner_text()
                page.locator("#annual-amount").fill("200")
                assert "279.56" in page.locator("#annual-total").inner_text()
                page.locator("#annual-direction").select_option("from")
                page.locator("#annual-amount").fill("139.78")
                expect(page.locator("#annual-total")).to_contain_text("USD 100.00")
                page.locator("#trend summary").click()
                expect(page.locator("#trend tbody")).to_contain_text("1.3978")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.locator('#trend button',has_text='2019').click()
                assert page.locator('#annual-year').input_value() == '2019'
                assert page.locator('#annual-link').get_attribute('href') == '?currency=USD&year=2019'
                assert page.locator('#trend .rate-bar').count() >= 9
                with page.expect_download() as captured:
                    page.locator('#download-history').click()
                csv = captured.value.path().read_text()
                assert '2025,USD,1.3978' in csv and '139.78' not in csv
                page.locator("#annual-year").select_option("2025")
                page.locator("#annual-currency").select_option("VND")
                assert "No annual rate published" in page.locator("#annual-total").inner_text()
                page.locator("#annual-year").select_option("2017")
                assert "0.000057 CAD" in page.locator("#annual-detail").inner_text()
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                offline = browser.new_page(java_script_enabled=False)
                offline.goto(annual)
                offline.locator("details[data-year='2025'] summary").click()
                assert "1.3978" in offline.locator("details[data-year='2025'] tbody").inner_text()
                assert offline.locator("#annual-form").is_hidden()
                offline.close()
                assert not errors, errors
                browser.close()
            print("Browser checks passed: API/manual comparison, earlier rate date, safe rendering, JSON round-trip, input invalidation and mobile layout")
        finally: server.shutdown()
if __name__ == "__main__": main()
