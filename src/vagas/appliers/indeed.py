"""Indeed: 'Candidatura simplificada' (smartapply) e redirecionamento externo."""
from __future__ import annotations

import re
from urllib.parse import urlparse

from rich.console import Console

from .. import forms, humanize as h
from ..browser import Page
from ..db import Job
from ..forms import FlowResult
from ..sources.indeed import APPLY_SELS, EXTERNAL_SELS, already_applied
from .base import Applier, ApplyContext
from .flow import run_form_flow
from .registry import detect_ats, get_applier

console = Console()

UPLOAD_OPTION_RE = re.compile(r"carregar( um| seu| novo)? curr|enviar( um| seu)? curr|upload( a| your)?( new)? resume|fazer upload", re.I)


# sessão deslogada: "Candidatar-se no site da empresa" abre o modal "Crie ou acesse uma conta antes de se candidatar…"
LOGIN_MODAL_RE = re.compile(r"(crie ou acesse uma conta|create or sign in to an account)[\s\S]{0,80}(antes de se candidatar|before applying)", re.I)


def _first_visible(page: Page, sels: list[str]):
    for sel in sels:
        try:
            loc = page.locator(sel)
            for i in range(min(loc.count(), 3)):
                b = loc.nth(i)
                if b.is_visible() and b.is_enabled():
                    return b
        except Exception:
            continue
    return None


def blocked(ctx: ApplyContext, page: Page) -> FlowResult | None:
    """Cloudflare ("Verificação adicional necessária") ou login do Indeed que não saiu sozinho.

    O robô não resolve captcha (regra do projeto). Antes isso virava "link para site da empresa não
    encontrado"/"site externo não abriu" e queimava a vaga; ~100 falhas em 2 semanas eram isso.
    Agora devolve "blocked": a vaga volta para a fila sem gastar tentativa e o Indeed pausa.
    """
    try:
        cp = ctx.browser.detect_checkpoint(page)
    except Exception:
        cp = None
    if not cp and "indeed.com" in (page.url or ""):
        try:
            if LOGIN_MODAL_RE.search(page.locator("body").inner_text(timeout=2000)[:3000]):
                cp = "login"
        except Exception:
            pass
    if cp and "indeed.com" in (page.url or ""):
        forms.dump_learn(page, f"indeed_block_{cp}", "indeed", [], f"Indeed bloqueou: {cp}", 0)
        return FlowResult("blocked", f"Indeed pediu verificação ({cp})")
    return None


class IndeedApplyApplier(Applier):
    name = "indeed_apply"

    def apply(self, ctx: ApplyContext, page: Page, job: Job) -> FlowResult:
        if job.external_id not in page.url:
            ctx.browser.goto(page, job.url)
            h.medium()
        if b := blocked(ctx, page):
            return b
        if already_applied(page):
            return FlowResult("already_applied", "Indeed marca esta vaga como já aplicada")
        btn = _first_visible(page, APPLY_SELS)
        if btn is None:
            return FlowResult("failed", "botão Indeed Apply não encontrado")
        target = page
        href = btn.get_attribute("href") or ""
        if (urlparse(href).hostname or "").lower() == "smartapply.indeed.com":
            target = page.context.new_page()
            target.goto(href, wait_until="domcontentloaded", timeout=45000)
        else:
            try:
                with page.context.expect_page(timeout=8000) as np:
                    h.click(btn)
                target = np.value
                target.wait_for_load_state("domcontentloaded", timeout=45000)
            except Exception:
                h.medium()
        h.medium()
        if not ctx.browser.ensure_ok(target):
            return blocked(ctx, target) or FlowResult("failed", "checkpoint no Indeed não resolvido")

        def pre_step(p: Page, step: int) -> None:
            # prefere enviar o currículo adaptado em vez do currículo salvo no Indeed
            b = forms.find_button(p, UPLOAD_OPTION_RE)
            if b is not None:
                try:
                    if b.is_visible():
                        h.click(b)
                        h.short()
                except Exception:
                    pass

        res = run_form_flow(ctx, target, job, ats="indeed", pre_step=pre_step)
        if res.status == "applied":
            forms.screenshot_evidence(target, job.id)
        if target is not page:
            try:
                target.close()
            except Exception:
                pass
        return res


class IndeedExternalApplier(Applier):
    name = "indeed_external"

    def apply(self, ctx: ApplyContext, page: Page, job: Job) -> FlowResult:
        if job.external_id not in page.url:
            ctx.browser.goto(page, job.url)
            h.medium()
        if b := blocked(ctx, page):
            return b
        # anúncio removido ("Não encontrada | Indeed"): não é falha do robô
        try:
            if forms.CLOSED_RE.search(page.title() or "") or forms.CLOSED_RE.search(forms.page_text(page)[:1500]) or re.search(r"n[aã]o encontrada|n[aã]o foi poss[ií]vel encontrar|this job has expired|job not found", (page.title() or "") + " " + forms.page_text(page)[:800], re.I):
                return FlowResult("skipped", "anúncio não encontrado/expirado no Indeed")
        except Exception:
            pass
        if _first_visible(page, APPLY_SELS) is not None:
            job.apply_type = "indeed_apply"
            ctx.db.save_job(job)
            return IndeedApplyApplier().apply(ctx, page, job)
        a = _first_visible(page, EXTERNAL_SELS)
        newp: Page | None = None
        if a is None:
            # botão "Candidatar-se no site da empresa" não achado (layout novo/scroll): a descoberta guardou o link
            # "applystart" do Indeed, que redireciona para o site da empresa
            ext = job.external_url or ""
            if "indeed.com/applystart" in ext or "indeed.com/rc/clk" in ext:
                try:
                    page.goto(ext, wait_until="domcontentloaded", timeout=45000)
                    h.medium()
                    if "indeed.com" not in (page.url or ""):
                        newp = page
                except Exception:
                    pass
            if newp is None:
                if b := blocked(ctx, page):
                    return b
                forms.dump_learn(page, job.id, "indeed", [], "link para site da empresa não encontrado", 0)
                return FlowResult("failed", "link para site da empresa não encontrado")
        else:
            try:
                with page.context.expect_page(timeout=15000) as np:
                    h.click(a)
                newp = np.value
                newp.wait_for_load_state("domcontentloaded", timeout=45000)
            except Exception:
                h.medium()
                if "indeed.com" not in page.url:
                    newp = page
        if newp is None:
            if b := blocked(ctx, page):
                return b
            forms.dump_learn(page, job.id, "indeed", [], "site externo não abriu", 0)   # antes saía sem dump: 60 falhas sem pista
            return FlowResult("failed", "site externo não abriu")
        h.medium()
        job.external_url = newp.url
        host = urlparse(newp.url).hostname or ""
        job.ats = detect_ats(newp.url, ctx.settings.ats.known_hosts)
        console.print(f"[dim]  externo: {job.ats} · {newp.url[:100]}[/]")
        if any(host == s or host.endswith("." + s) for s in ctx.settings.ats.skip_hosts):
            res = FlowResult("failed", f"host ignorado por configuração: {host}")
        else:
            res = get_applier(job.ats).apply(ctx, newp, job)
        if newp is not page:
            try:
                newp.close()
            except Exception:
                pass
        return res
