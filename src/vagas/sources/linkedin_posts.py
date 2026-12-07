"""Posts do LinkedIn que pedem currículo por e-mail (4/12, candidatura por e-mail: `vagas/emailapply.py`).

Busca de CONTEÚDO na conta logada do bot (`/search/results/content/`, mais recentes, últimas 24 h ou semana).
Cada post com papel de dev e um e-mail de candidatura vira uma vaga `source=linkedin_posts`, `apply_type=email`,
com o texto do post como descrição. A classificação e os filtros (dev, nível, remoto/região) são os de sempre.
"""
from __future__ import annotations

import hashlib
import re
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from .. import humanize as h
from ..browser import Browser, Page
from ..config import Search
from ..db import Job
from ..emailapply import ROLE_RE, company_from_email, find_apply_email, title_from_text
from .base import Found, Source, clean

# "Ver mais" dos posts truncados: o e-mail costuma estar no fim
EXPAND_JS = r"""() => {
  let n = 0;
  for (const b of document.querySelectorAll('button, [role=button]')) {
    const t = (b.innerText || b.getAttribute('aria-label') || '').trim();
    if (/^(…|\.\.\.)?\s*(ver mais|mais|see more|more|exibir mais)$/i.test(t) && b.offsetParent !== null) {
      try { b.click(); n++; } catch (e) {}
    }
    if (n >= 40) break;
  }
  return n;
}"""

# Um bloco por post com e-mail. Usa os contêineres conhecidos (data-urn de activity, feed-shared-update) e, se a
# página mudar, cai em "o menor ancestral com texto suficiente" de cada texto com @.
POSTS_JS = r"""() => {
  const EM = /[A-Za-z0-9][\w.+-]*@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+/;
  // 4/12: busca nova do LinkedIn (SDUI): card = role=listitem com componentkey "update-card…", texto em expandable-text-box
  const sdui = [...document.querySelectorAll('[role="listitem"][componentkey*="update-card"]')];
  if (sdui.length) {
    const out = [];
    for (const c of sdui) {
      const all = (c.innerText || '');
      const box = [...c.querySelectorAll('[data-testid="expandable-text-box"]')].map(e => e.innerText || '').join('\n');
      const text = (box || all).trim();
      if (!EM.test(text) && !EM.test(all)) continue;
      const lines = all.split('\n').map(s => s.trim()).filter(Boolean);
      const k = lines.findIndex(l => /^publica[çc][aã]o no feed$|^feed post$/i.test(l));
      const actor = lines[k + 1] || '';
      const time = lines.find(l => /^h[aá]\s+\d|^\d+\s*(min|h|d|sem|w)\b/i.test(l)) || '';
      const prof = c.querySelector('a[href*="/in/"], a[href*="/company/"]');
      out.push({ urn: c.getAttribute('componentkey') || '', link: '', profile: prof ? prof.href : '', actor, time,
                 text: (EM.test(text) ? text : all).slice(0, 8000) });
    }
    return out;
  }
  const sel = '[data-urn*="activity"], [data-id*="activity"], .feed-shared-update-v2, [data-view-name="feed-full-update"], [role="article"]';
  let cards = [...document.querySelectorAll(sel)];
  if (!cards.length) {
    const seen = new Set();
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      if (!EM.test(node.nodeValue || '')) continue;
      let el = node.parentElement;
      while (el && el !== document.body && (el.innerText || '').length < 400 && el.tagName !== 'LI') el = el.parentElement;
      if (el && !seen.has(el)) { seen.add(el); cards.push(el); }
    }
  }
  const out = [];
  for (const c of cards) {
    const text = (c.innerText || '').trim();
    if (text.length < 60 || !EM.test(text)) continue;
    if (cards.some(o => o !== c && c.contains(o) && EM.test(o.innerText || ''))) continue;   // só o mais interno
    const holder = c.closest('[data-urn]') || c;
    const urn = c.getAttribute('data-urn') || c.getAttribute('data-id') || holder.getAttribute('data-urn') || '';
    const a = c.querySelector('a[href*="/feed/update/"], a[href*="/posts/"]');
    const actorEl = c.querySelector('.update-components-actor__title, .update-components-actor__name, [data-view-name="feed-actor-name"], .feed-shared-actor__name');
    const timeEl = c.querySelector('.update-components-actor__sub-description, .feed-shared-actor__sub-description, time');
    out.push({ urn, link: a ? a.href : '', actor: actorEl ? actorEl.innerText.trim().split('\n')[0] : '',
               time: timeEl ? timeEl.innerText.trim() : '', text: text.slice(0, 8000) });
  }
  return out;
}"""

AGE_RE = re.compile(r"\b(\d+)\s*(min|h|hr|d|dia|sem|w|m[eê]s|mo)\b", re.I)


def post_age(text: str) -> str | None:
    """'2 h •' / '1 d' / '3 sem' (linha de tempo do post) -> ISO UTC."""
    m = AGE_RE.search(text or "")
    if not m:
        return None
    n, u = int(m.group(1)), m.group(2).lower()
    if u.startswith("min"):
        d = timedelta(minutes=n)
    elif u.startswith("h"):
        d = timedelta(hours=n)
    elif u.startswith("d"):
        d = timedelta(days=n)
    elif u in ("sem", "w"):
        d = timedelta(weeks=n)
    else:
        d = timedelta(days=30 * n)
    return (datetime.now(timezone.utc) - d).isoformat(timespec="seconds")


def _post_text(raw: str) -> str:
    """Tira o lixo da interface do card (curtir, comentar, seguir…), mantendo as linhas do post."""
    junk = re.compile(r"^(curtir|comentar|compartilhar|enviar|repostar|gostei|seguir|\+ seguir|like|comment|repost|send|follow|"
                      r"…?\s*ver mais|see more|ver tradução|see translation|\d+ coment[aá]rios?|\d+ comments?|\d+ compartilhamentos?|"
                      r"\d+ reposts?|publica[çc][aã]o de|feed post)$", re.I)
    lines = [l.strip() for l in (raw or "").splitlines()]
    return "\n".join(l for l in lines if l and not junk.match(l))


def parse_posts(items: list[dict], own: str = "") -> list[Found]:
    """Converte os blocos lidos da página em vagas (só post com papel de dev E e-mail de candidatura)."""
    out: list[Found] = []
    seen: set[str] = set()
    for it in items or []:
        text = _post_text(it.get("text") or "")
        if not ROLE_RE.search(text):
            continue
        addr = find_apply_email(text, own=own)
        if not addr:
            continue
        urn = re.search(r"urn:li:activity:(\d+)", it.get("urn") or "") or re.search(r"activity[:-](\d+)", it.get("link") or "")
        # sem número de activity (busca nova do LinkedIn): id = e-mail + começo do texto, estável entre buscas
        ext = urn.group(1) if urn else hashlib.sha1((addr + re.sub(r"\W+", "", text[:400].lower())).encode("utf-8")).hexdigest()[:16]
        title = title_from_text(text)
        key = (addr, title.lower())
        if ext in seen or key in seen:   # o mesmo post (ou repost) aparece em várias buscas
            continue
        seen.update({ext, key})
        url = it.get("link") or (f"https://www.linkedin.com/feed/update/urn:li:activity:{ext}/" if urn else "")
        if not url:   # o card novo não traz o link do post: busca pelo começo do texto, que leva a ele
            words = " ".join(re.findall(r"[\wÀ-ÿ]+", text)[:10])
            url = "https://www.linkedin.com/search/results/content/?keywords=" + quote(f'"{words}"')
        actor = clean(it.get("actor") or "")
        posted = post_age(it.get("time") or "") or datetime.now(timezone.utc).isoformat(timespec="seconds")
        out.append(Found(source="linkedin_posts", external_id=ext, url=url,
                         title=title, company=company_from_email(addr, actor), location="",
                         posted_at=posted, apply_hint="email", ats="email",
                         extra={"description": text, "apply_email": addr, "actor": actor}))
    return out


class LinkedInPostsSource(Source):
    name = "linkedin_posts"
    needs_browser = True

    def search(self, browser: Browser, page: Page, search: Search, max_pages: int) -> list[Found]:
        from .. import inbox
        from ..config import load_settings
        window = "past-24h" if search.seconds <= 86400 else "past-week"
        url = ("https://www.linkedin.com/search/results/content/?keywords=" + quote(search.query) +
               f"&datePosted=%22{window}%22&sortBy=%22date_posted%22&origin=FACETED_SEARCH")
        browser.goto(page, url)
        time.sleep(3)
        if re.search(r"/(login|authwall|checkpoint|uas/login)", page.url or ""):
            raise RuntimeError("LinkedIn deslogado: busca de posts precisa da conta do bot (Contas e logins → Entrar)")
        try:
            scrolls = max(1, load_settings().email_apply.post_scrolls)
        except Exception:
            scrolls = 6
        items: dict[str, dict] = {}
        for _ in range(scrolls):
            try:
                page.evaluate(EXPAND_JS)
                time.sleep(0.8)
                for it in page.evaluate(POSTS_JS) or []:
                    items[(it.get("urn") or "") + (it.get("text") or "")[:200]] = it
                page.mouse.wheel(0, 2400)
            except Exception:
                break
            time.sleep(2.0)
        own, _ = inbox.credentials()
        return parse_posts(list(items.values()), own=own)

    def fetch_details(self, browser: Browser, page: Page, job: Job) -> None:
        """O texto do post já é a descrição; sem ele não há o que ler (o post pode ter sido apagado)."""
        if not (job.description or "").strip():
            raise RuntimeError("post sem texto (apagado?)")
