"""Optional browser integration test. pip install playwright; chromium executable."""
import sys,pathlib,subprocess,tempfile,time,urllib.request,json,os
from playwright.sync_api import sync_playwright
ROOT=pathlib.Path(__file__).resolve().parents[1]
def state(url):
    return json.load(urllib.request.urlopen(url+"/api/state",timeout=3))
with tempfile.TemporaryDirectory() as d:
    url="http://127.0.0.1:8127"
    p=subprocess.Popen([sys.executable,str(ROOT/"server.py"),"--demo","--port","8127","--data",d,"--interval","10"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    try:
        for i in range(60):
            try:
                s=state(url)
                if s["scanned"]:break
            except Exception:pass
            time.sleep(.2)
        else:raise RuntimeError("Server not ready")
        print("demo server",s["catalog"] if "catalog" in s else len(s["markets"]),s["scanned"],s["total"],flush=True)
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"),args=["--no-sandbox"])
            for width in (320,390,768,1280):
                page=browser.new_page(viewport={"width":width,"height":844},is_mobile=width<500,has_touch=width<500,bypass_csp=True)
                errors=[];page.on("pageerror",lambda e: errors.append(str(e)))
                page.goto(url);page.wait_for_function("document.querySelector('#mode').textContent==='DÉMONSTRATION'")
                assert "$" in page.locator("#total").inner_text()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"),width
                page.locator('nav [data-nav=markets]').click()
                page.wait_for_selector(".marketrow")
                page.wait_for_function("document.querySelector('#symbolName').textContent!=='Choisis un marché'")
                page.locator("#count").select_option("60")
                page.locator("#zoomIn").click()
                page.locator("#marketSearch").fill("DEMO-B");assert page.locator(".marketrow").count()==1
                page.locator(".marketrow").click()
                assert "DEMO-B" in page.locator("#symbolName").inner_text()
                page.locator('nav [data-nav=brain]').click()
                assert page.locator("#brain").is_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"),width
                page.locator('nav [data-nav=settings]').click();page.get_by_text('Tester un fichier CSV').click();assert page.locator("#csvFile").is_visible()
                page.locator('nav [data-nav=home]').click()
                if width==320:
                    page.get_by_text('Mettre en pause ou arrêter').click();page.locator('[data-control=pause]').click();page.wait_for_selector('[data-control=resume]:not([disabled])');page.locator('[data-control=resume]').click();page.wait_for_selector('#recent summary')
                page.locator('nav [data-nav=history]').click();page.wait_for_selector("#journal *");page.locator('#journal summary').first.click();assert page.locator('#journal .row p').first.is_visible()
                page.locator('#history .seg [data-nav=stats]').click();assert page.locator('#versusChart').is_visible() and page.locator('nav [data-nav=history]').get_attribute('aria-current')=='page'
                page.locator('nav [data-nav=home]').click()
                assert not errors,errors
                if width==390: page.screenshot(path="/tmp/atlas20-mobile.png",full_page=True)
                page.close()
            # Browser closes; verify background scan continues without browser.
            browser.close()
        beat=state(url)["heartbeat"]; time.sleep(11);assert state(url)["heartbeat"]>beat
        print("UI responsive 320/390/768/1280; engine alive after browser close: OK")
    finally:
        p.terminate();p.wait(timeout=10)
        if p.stdout:print(p.stdout.read().decode())
