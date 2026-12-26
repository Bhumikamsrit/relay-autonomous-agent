"""Opt-in real Chromium adapter test with inert local HTML fixture (no network)."""
from relay.research import browser_extract

if __name__=="__main__":
    result=browser_extract(
        '<html><body><h1>Read-only research</h1><p>Evidence</p>'
        '<a href="/docs">Documentation</a><script>document.body.innerHTML="Bad";</script></body></html>',
        "https://example.com/"
    )
    assert result["headings"]==["Read-only research"],result
    assert "Evidence" in result["text"] and "Bad" not in result["text"],result
    assert result["links"]==["https://example.com/docs"],result
    print("Chromium snapshot smoke passed (script not executed).")
