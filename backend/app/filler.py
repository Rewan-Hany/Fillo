import os, ipaddress, socket, base64
from urllib.parse import urlparse

def validate_url(url: str):
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname: raise ValueError("Only http(s) URLs are allowed")
    if u.hostname in ("localhost", "127.0.0.1", "::1") and os.getenv("FILLO_ALLOW_LOCAL", "0") == "1":
        return  # explicit opt-in for testing your own local forms; never enabled by default
    for ai in socket.getaddrinfo(u.hostname, None):  # block internal networks (SSRF protection)
        ip = ipaddress.ip_address(ai[4][0].split("%")[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved: raise ValueError("Private/internal addresses are blocked")

JS = r"""() => {
 const clean = text => (text || '').replace(/[\u200e\u200f]/g,'').replace(/\s+/g,' ').replace(/\s*\*\s*$/, '').trim();
 const lab = e => {
   const question=e.closest('[role="listitem"],[data-params]');
   const heading=question?.querySelector('[role="heading"],h2,h3,h4');
   const ids=(e.getAttribute('aria-labelledby')||'').trim().split(/\s+/);
   const refs=ids.map(id=>document.getElementById(id)).filter(Boolean);
   const title=refs.find(el=>el.matches('[role="heading"],h2,h3,h4'));
   if (!['checkbox','radio'].includes(e.type) && clean(heading?.innerText))
     return clean(heading.innerText);
   if (title && clean(title.innerText)) return clean(title.innerText);
   const labelled=clean(refs.map(el=>el.textContent).join(' '));
   if(labelled) return labelled;
   const label=e.labels?.[0]?.cloneNode(true);
   label?.querySelectorAll('input,select,textarea').forEach(el=>el.remove());
   return clean(label?.textContent)||clean(e.getAttribute('aria-label'))||clean(e.placeholder)||clean(e.name);
 };
 const dsc = e => { const ids=(e.getAttribute('aria-describedby')||'').split(' ').filter(Boolean); let t=ids.map(i=>document.getElementById(i)?.innerText||'').join(' ').trim();
   if(!t){ const h=e.parentElement?.querySelector('small,.help,.hint,.description'); if(h&&!h.contains(e)) t=h.innerText; } return (t||e.title||'').trim(); };
 const sec = e => (e.closest('fieldset')?.querySelector('legend')?.innerText||'').trim();
 const out=[], radios={};
 document.querySelectorAll('input,select,textarea').forEach((e,i)=>{
  const ty=(e.type||e.tagName).toLowerCase();
  if(['hidden','submit','button','password','file','reset','image'].includes(ty)) return;
  if(ty==='radio'){ let g=radios[e.name];
    if(!g){g=radios[e.name]={id:'r:'+e.name,type:'radio',options:[],required:false,description:'',section:'',label:(e.closest('fieldset')?.querySelector('legend')?.innerText||e.name).trim()}; out.push(g);}
    g.options.push({label:lab(e)||e.value,value:e.value}); g.required=g.required||e.required; return; }
  e.setAttribute('data-fillo',i);
  const f={id:'d:'+i,type:ty==='select-one'?'select':ty==='textarea'?'textarea':ty,label:lab(e),options:[],required:!!(e.required||e.getAttribute('aria-required')==='true'),description:dsc(e),placeholder:e.placeholder||'',maxlength:e.maxLength>0?e.maxLength:null,minlength:e.minLength>0?e.minLength:null,pattern:e.pattern||null,name:e.name||'',section:sec(e)};
  if(f.type==='select') f.options=[...e.options].filter(o=>o.value).map(o=>({label:o.text.trim(),value:o.value}));
  out.push(f); });
 return out; }"""

def _open(p, url, headed=False):
    b = p.chromium.launch(headless=not headed)
    pg = b.new_page(); pg.goto(url, timeout=20000)
    return b, pg

def analyze(url: str) -> list[dict]:
    validate_url(url)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b, pg = _open(p, url)
        try:
            fields = pg.evaluate(JS)
            if not fields or not any(f["label"] for f in fields):
                raise ValueError("No question titles found. Use a public responder link, not the editor or preview.")
            return fields
        finally: b.close()

def fill(url: str, items: list[dict]) -> dict:
    """Fills only user-approved items. NEVER submits the form."""
    validate_url(url)
    from playwright.sync_api import sync_playwright
    results = []
    with sync_playwright() as p:
        b, pg = _open(p, url, os.getenv("FILLO_HEADED") == "1")
        try:
            pg.evaluate(JS)
            for it in items:
                try:
                    kind, ref = it["field_id"].split(":", 1)
                    if kind == "r":
                        loc = pg.locator(f'input[type=radio][name="{ref}"]')
                        for i in range(loc.count()):
                            el = loc.nth(i); lbl = el.evaluate("e=>(e.closest('label')?.innerText||e.value)").strip()
                            if lbl == it["value"] or el.get_attribute("value") == it["value"]: el.check(); break
                        else: raise ValueError("option not found")
                    else:
                        loc = pg.locator(f'[data-fillo="{ref}"]')
                        if it.get("type") == "checkbox": loc.set_checked(str(it["value"]).lower() in ("true", "yes", "1"))
                        elif loc.evaluate("e=>e.tagName") == "SELECT": loc.select_option(label=it["value"])
                        else: loc.fill(it["value"])
                    results.append({**it, "result": "filled"})
                except Exception as e:
                    results.append({**it, "result": "failed", "error": str(e)[:120]})
            shot = base64.b64encode(pg.screenshot(full_page=True)).decode()
        finally: b.close()
    return {"results": results, "screenshot": shot, "submitted": False}
