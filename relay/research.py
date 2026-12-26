"""Read-only research: configured public pages, capped GET, inert browser parsing."""
import os, json, ipaddress, socket, urllib.request, urllib.error
from urllib.parse import urlparse, urljoin
from html.parser import HTMLParser
from .tools import ToolError, TransientError, NoRedirect

def aliases():
    obj=json.loads(os.getenv("RELAY_PAGES","{}"))
    if not isinstance(obj,dict): raise ToolError("RELAY_PAGES must be a JSON object")
    return obj

def destination(alias):
    config=aliases()
    url=config.get(alias)
    if not isinstance(url,str): raise ToolError("Page alias not configured")
    p=urlparse(url)
    if p.scheme!="https" or not p.hostname or p.username or p.password or p.fragment or p.port not in (None,443):
        raise ToolError("Page must be an operator-configured public HTTPS URL without credentials")
    return url

def fetch(url):
    # Exact operator-configured URL, no redirects, no cookies or proxy. DNS check
    # is defense-in-depth, NOT a substitute for production network isolation.
    try:
        addresses=socket.getaddrinfo(urlparse(url).hostname,443,type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
            raise ToolError("Page host must resolve to public addresses")
    except socket.gaierror as e: raise TransientError("Page DNS lookup failed") from e
    opener=urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
    req=urllib.request.Request(url,headers={"User-Agent":"RelayResearch/2.0","Accept":"text/html"})
    try:
        with opener.open(req,timeout=10) as res:
            if res.headers.get_content_type() not in ("text/html","application/xhtml+xml"): raise ToolError("Page must return HTML")
            body=res.read(250001)
            if len(body)>250000: raise ToolError("Page exceeds 250 KB")
            return body.decode(res.headers.get_content_charset() or "utf-8",errors="replace")
    except urllib.error.HTTPError as e:
        if e.code==429 or e.code>=500: raise TransientError(f"Page HTTP {e.code}") from e
        raise ToolError(f"Page HTTP {e.code}") from e
    except (urllib.error.URLError,TimeoutError) as e: raise TransientError("Page network error") from e

class Extract(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.skip=0; self.parts=[]; self.headings=[]; self.links=[]; self.heading=None; self.link=None
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style","template","noscript"): self.skip+=1
        if self.skip:return
        if tag in ("h1","h2","h3"): self.heading=[]
        if tag=="a": self.link=dict(attrs).get("href")
    def handle_endtag(self,tag):
        if tag in ("script","style","template","noscript"):
            self.skip=max(0,self.skip-1);return
        if self.skip:return
        if tag in ("h1","h2","h3") and self.heading is not None:
            self.headings.append(" ".join(self.heading));self.heading=None
        if tag=="a" and self.link:
            self.links.append(self.link);self.link=None
    def handle_data(self,data):
        if self.skip:return
        text=" ".join(data.split())
        if text:self.parts.append(text)
        if self.heading is not None and text:self.heading.append(text)

def extract(html,url):
    parser=Extract();parser.feed(html)
    return {"url":url,"text":" ".join(parser.parts)[:8000],"headings":parser.headings[:30],"links":safe_links(parser.links,url),"method":"static HTML extraction"}

def safe_links(links,url):
    out=[]
    for link in links:
        v=urljoin(url,link); p=urlparse(v)
        if p.scheme=="https" and p.hostname and not p.username and not p.password and v not in out:out.append(v)
    return out[:30]

def browser_extract(html,url):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e: raise ToolError("Browser tool requires Playwright; run setup-browser.bat or see README") from e
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            try:
                context=browser.new_context(java_script_enabled=False,service_workers="block",offline=True)
                context.route("**/*", lambda route:route.abort())
                page=context.new_page()
                page.set_content(html,wait_until="domcontentloaded",timeout=8000)
                # The browser never navigates to external destinations; it renders the fetched snapshot.
                text=page.locator("body").inner_text(timeout=5000)[:8000]
                headings=page.locator("h1,h2,h3").all_inner_texts()[:30]
                links=page.locator("a[href]").evaluate_all("(nodes) => nodes.map(n => n.getAttribute('href'))")
                return {"url":url,"text":text,"headings":headings,"links":safe_links(links,url),"method":"isolated Chromium snapshot"}
            finally: browser.close()
    except Exception as e: raise ToolError(f"Chromium research unavailable ({type(e).__name__}); use read_page or install browser") from e

def read(alias,browser=False,approved_url=None):
    url=destination(alias)
    if approved_url is not None and url!=approved_url: raise ToolError("Page destination changed since approval")
    html=fetch(url)
    return browser_extract(html,url) if browser else extract(html,url)
