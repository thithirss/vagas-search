"""Candidatura por e-mail (4/12, pedido do usuário: "mandar currículo por e-mail para vagas que têm e-mail").

Fontes das vagas:
  - posts do LinkedIn em que o recrutador pede "envie seu currículo para x@y" (`sources/linkedin_posts.py`);
  - vaga comum (LinkedIn/Indeed/Gupy) cujo caminho pelo site falhou, mas a descrição traz o e-mail de candidatura
    (`Pipeline.process` troca o canal para "email" uma vez).

A vaga passa pela MESMA classificação e pelos mesmos filtros das outras (dev, nível, remoto ou região, idade, inglês).
O envio usa o Gmail do usuário (SMTP, senha de app de `GMAIL_APP_PASSWORD`, a mesma do leitor de retornos), com o
currículo adaptado à vaga em anexo e uma mensagem curta feita só com fatos do perfil. Cópia de cada mensagem em
`data/email_apply/<data>/<vaga>.eml`. No ensaio (`--dry-run`) só a cópia é gravada.
"""
from __future__ import annotations

import email.utils
import re
import smtplib
import unicodedata
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

from .appliers.base import Applier, ApplyContext
from .config import DATA_DIR
from .forms import FlowResult

EMAIL_RE = re.compile(r"[A-Za-z0-9][\w.+-]*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
# endereços que aparecem em descrição mas NÃO recebem candidatura (acessibilidade, LGPD, segurança, vendas…)
BAD_LOCAL_RE = re.compile(
    r"^(accommodat|[\w.-]*accomm|reasonable|accessib|acessib|dpo|privac|lgpd|data\.?protection|security|seguranca|abuse|no-?reply|"
    r"do-?not-?reply|donotreply|naoresponda|nao-?responda|compliance|etica|ethics|ouvidoria|sac|financeiro|cobranca|billing|"
    r"comercial|vendas|sales|suporte|support|help|ajuda|marketing|imprensa|press|juridico|legal|nfe|fiscal|contabil|"
    r"compras|purchas|parceri|partner|investor|ri@|faleconosco|denuncia|whistle)", re.I)
BAD_DOMAIN_RE = re.compile(r"(^|\.)(linkedin\.com|example\.(com|org)|email\.com|dominio\.com|empresa\.com|sentry\.io|"
                           r"employ-ability\.org\.uk|wixpress\.com)$", re.I)
FREE_MAIL_RE = re.compile(r"(^|\.)(gmail|googlemail|hotmail|outlook|live|yahoo|icloud|bol|uol|terra|ig|protonmail|msn)\.", re.I)
# o e-mail precisa estar perto de um pedido de currículo/candidatura (senão é contato genérico)
CV_RE = re.compile(r"curr[ií]cul|\bcv\b|\bcvs\b|r[eé]sum[eé]|candidat|interessad|aplica[çc]|\bapply\b|portf[oó]lio|"
                   r"envi[ea]|enviar|encaminh|mande|manda|send|submit|inbox|direct|vaga|oportunidade", re.I)
# o e-mail está numa frase de ajuda/acessibilidade/privacidade, não de candidatura (SAP, Zendesk, Docusign…)
HELP_CTX_RE = re.compile(r"accommodat|acomoda[çc]|adapta[çc][oõ]es|disabilit|defici[eê]ncia|assistance|technical difficult|"
                         r"questions about|d[uú]vidas sobre|ai is used|scam|fraud|golpe|privacy|privacidade|seus dados|personal data", re.I)
STRONG_RE = re.compile(r"curr[ií]cul|\bcv\b|\bcvs\b|r[eé]sum[eé]", re.I)
ROLE_RE = re.compile(
    r"desenvolvedor[a(]?|developer|programador[a(]?|engenheir[oa]\(?a?\)? de (software|dados|sistemas)|software engineer|"
    r"analista (de )?(sistemas|desenvolvimento|programador)|full[ -]?stack|front[ -]?end|back[ -]?end|tech lead|"
    r"\bdev\b|mobile|android|\bios\b|react|angular|\.net|java\b|python|php|node|flutter|salesforce|sap\b|abap|delphi", re.I)


def _fold(s: str) -> str:
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


def usable_address(addr: str, own: str = "") -> bool:
    a = (addr or "").strip().lower().rstrip(".")
    if not EMAIL_RE.fullmatch(a):
        return False
    local, _, domain = a.partition("@")
    if own and a == own.strip().lower():
        return False
    if BAD_LOCAL_RE.search(local) or BAD_DOMAIN_RE.search(domain):
        return False
    if re.search(r"\.(png|jpe?g|gif|svg|webp|pdf)$", a):
        return False
    return True


def find_apply_email(text: str | None, own: str = "") -> str | None:
    """E-mail de candidatura citado no texto, ou None. Precisa de um pedido de currículo/candidatura por perto
    (até 250 caracteres antes ou 80 depois); com vários, ganha o mais perto de "currículo/CV"."""
    t = text or ""
    best, best_score = None, 0
    for m in EMAIL_RE.finditer(t):
        addr = m.group(0).rstrip(".").lower()
        if not usable_address(addr, own):
            continue
        before, after = t[max(0, m.start() - 250):m.start()], t[m.end():m.end() + 80]
        near = before + " " + after
        if not CV_RE.search(near) or HELP_CTX_RE.search(before[-160:]):
            continue
        score = 1
        if STRONG_RE.search(near):
            score += 2
            close = before[-90:] + after[:40]
            if STRONG_RE.search(close):
                score += 2
        if re.search(r"(rh|recrut|talent|vagas?|selec|careers?|jobs?|people|pessoas|hr|recruit|hiring|curriculo)", addr.split("@")[0]):
            score += 1
        if score > best_score:
            best, best_score = addr, score
    return best


def company_from_email(addr: str, fallback: str = "") -> str:
    """Nome da empresa pelo domínio do e-mail ("rh@soft-cia.com.br" → "Soft Cia"); e-mail pessoal → fallback."""
    domain = (addr or "").split("@")[-1].lower()
    if not domain or FREE_MAIL_RE.search(domain):
        return fallback
    parts = [p for p in domain.split(".") if p not in ("com", "br", "net", "org", "io", "it", "co", "tech", "dev", "app",
                                                        "ai", "inf", "ind", "eng", "adv", "in", "global", "info", "biz", "me")]
    if parts and parts[0] in ("vagas", "rh", "mail", "email", "jobs", "careers", "recrutamento") and len(parts) > 1:
        parts = parts[1:]
    name = (parts[0] if parts else domain.split(".")[0]).replace("-", " ").replace("_", " ")
    return name.title() if len(name) > 3 else name.upper()


def title_from_text(text: str, fallback: str = "Desenvolvedor(a)") -> str:
    """Cargo de um post: a linha que cita um papel de dev (sem emoji/hashtag), cortada em ~90 caracteres."""
    for raw in (text or "").splitlines():
        line = re.sub(r"[^\w\s/().,&+#:%|-]", " ", raw)
        line = re.sub(r"#\w+", " ", line)
        line = re.sub(r"\s+", " ", line).strip(" -:|•.")
        if len(line) < 4 or EMAIL_RE.search(line):
            continue
        m = ROLE_RE.search(line)
        if not m:
            continue
        if len(line) > 90:   # frase longa: recorta em volta do papel
            s = max(0, m.start() - 25)
            line = line[s:s + 90].strip()
            line = re.sub(r"^\S*\s", "", line) if s else line
        line = re.sub(r"^(vaga|oportunidade|estamos contratando|contratando|hiring|we are hiring|job)\s*(de|para|:|-|\|)?\s*", "", line, flags=re.I)
        return line[:90].strip() or fallback
    return fallback


# ---------- mensagem ----------
def _stack_overlap(profile: dict, job) -> list[str]:
    sk = profile.get("skills") or {}
    mine = [str(x) for x in (sk.get("primary") or []) + (sk.get("secondary") or []) + (sk.get("also_experienced") or [])]
    wanted = [str(x) for x in ((job.classification or {}).get("stack") or [])]
    fm = {_fold(x): x for x in mine}
    out = []
    for w in wanted:
        fw = _fold(w)
        hit = fm.get(fw) or next((orig for k, orig in fm.items() if fw and (fw in k or k in fw) and min(len(fw), len(k)) >= 2), None)
        if hit and hit not in out:
            out.append(hit)
    return out[:6] or [str(x) for x in (sk.get("primary") or [])[:4]]


def _pitch_fallback(profile: dict, job) -> str:
    head = (profile.get("headline") or "desenvolvedor").strip()
    stack = _stack_overlap(profile, job)
    s = f"Sou {head[0].lower() + head[1:] if head else 'desenvolvedor'}"
    if stack:
        s += f", com experiência prática em {', '.join(stack[:-1]) + ' e ' + stack[-1] if len(stack) > 1 else stack[0]}"
    return s + "."


def _pitch_fallback_en(profile: dict, job) -> str:
    stack = _stack_overlap(profile, job)
    s = "I am a software developer"
    if stack:
        s += f" with hands-on experience in {', '.join(stack[:-1]) + ' and ' + stack[-1] if len(stack) > 1 else stack[0]}"
    return s + "."


SUBJECT_RE = re.compile(r"(?:assunto|subject|refer[eê]ncia|reference)\s*(?:do e-?mail|da mensagem)?\s*[:\-–]?\s*[\"“'‘]?([^\"”’\n]{3,90})", re.I)


def requested_subject(text: str, addr: str, title: str, name: str) -> str | None:
    """Assunto que a vaga pede ("com o assunto 'Dev PHP'"), procurado perto do e-mail. Modelos com colchetes
    ("[Nome da Vaga] – [Seu nome]") são preenchidos com o cargo e o nome."""
    t = text or ""
    i = t.lower().find((addr or "").lower()) if addr else -1
    if i < 0:
        return None
    m = SUBJECT_RE.search(t[max(0, i - 200):i + 200])
    if not m:
        return None
    subj = re.split(r"\s{2,}|\s(?:e|ou|and|or|at[eé]|until)\s", m.group(1))[0].strip(" .,;:-–\"“”'")
    subj = re.sub(r"\[\s*(nome da vaga|vaga|cargo|t[ií]tulo da vaga|position|job title)\s*\]", title, subj, flags=re.I)
    subj = re.sub(r"\[\s*(seu nome|nome|your name|name)\s*\]|\bSEU NOME\b", name, subj, flags=re.I)
    if "[" in subj or len(subj) < 3:
        return None
    return subj[:120]


def _pitch_llm(llm, profile: dict, job, english: bool = False) -> str:
    from .nextsteps import _profile_brief
    lang = "inglês" if english else "português do Brasil"
    out = llm.json(model=llm.cfg.cheap_model, purpose="email_apply", temperature=0.3, max_tokens=400,
                   system=(f"Você escreve UM parágrafo (2 ou 3 frases, até 380 caracteres) de um e-mail de candidatura, em "
                           f"{lang}, primeira pessoa, tom profissional e direto, sem clichês e sem saudação. "
                           "Ligue a experiência do candidato ao que a vaga pede usando SÓ fatos do perfil: nunca invente "
                           "tecnologia, empresa, número ou resultado, e não cite quantidade de anos de experiência. "
                           'Responda JSON {"paragrafo": "..."}.'),
                   user=(f"Vaga: {job.title or '?'} — {job.company or '?'}\nTexto da vaga:\n{(job.description or '')[:2500]}\n\n"
                         f"Perfil do candidato:\n{_profile_brief(profile)}"))
    p = re.sub(r"\s+", " ", str(out.get("paragrafo") or "")).strip()
    if not 40 <= len(p) <= 600 or claims_missing_tech(p, profile, job):
        return ""
    return p


def claims_missing_tech(text: str, profile: dict, job) -> list[str]:
    """Tecnologias da vaga que o parágrafo cita mas o perfil não tem (a IA "puxou" da vaga): parágrafo descartado."""
    sk = profile.get("skills") or {}
    mine = _fold(" ".join(str(x) for x in (sk.get("primary") or []) + (sk.get("secondary") or []) + (sk.get("also_experienced") or [])
                          + [str(e.get("stack") or "") for e in (profile.get("experiences") or [])]))
    out = []
    for t in (job.classification or {}).get("stack") or []:
        ft = _fold(str(t)).strip()
        if len(ft) < 2 or ft in mine:
            continue
        if re.search(r"(?<![\w.#+])" + re.escape(ft) + r"(?![\w#+])", _fold(text)):
            out.append(str(t))
    return out


def compose(profile: dict, job, llm=None, personalize: bool = True) -> tuple[str, str]:
    """(assunto, corpo) da candidatura. Sem IA (ou se ela falhar) o parágrafo vem de headline + stack em comum."""
    p = profile.get("personal") or {}
    name = (p.get("full_name") or "").strip()
    title = re.sub(r"\s+", " ", job.title or "Desenvolvedor(a)").strip()[:90]
    company = (job.company or "").strip()
    from .pipeline import guess_language
    english = guess_language(job.description or "") == "en"
    pitch = ""
    if llm is not None and personalize:
        try:
            pitch = _pitch_llm(llm, profile, job, english)
        except Exception:
            pitch = ""
    asked = requested_subject(job.description or "", find_apply_email(job.description) or "", title, name)
    contact = " · ".join(x for x in (p.get("phone"), p.get("linkedin"), p.get("github") or p.get("portfolio")) if x)
    if english:
        pitch = pitch or _pitch_fallback_en(profile, job)
        at = f" at {company}" if company and not re.search(r"@|recrutador", company, re.I) else ""
        subject = asked or (f"Application: {title}" + (f" | {name}" if name else ""))
        body = (f"Hello,\n\nI came across the {title} opening{at} and I would like to apply. My resume is attached.\n\n"
                f"{pitch}\n\nI am available for a conversation at your convenience.\n\nBest regards,\n{name}\n{contact}\n")
        return subject, body
    pitch = pitch or _pitch_fallback(profile, job)
    where = f" na {company}" if company and not re.search(r"@|recrutador", company, re.I) else ""
    subject = asked or (f"Candidatura: {title}" + (f" | {name}" if name else ""))
    body = (f"Olá, tudo bem?\n\n"
            f"Vi a oportunidade de {title}{where} e gostaria de me candidatar. Envio meu currículo em anexo.\n\n"
            f"{pitch}\n\n"
            f"Fico à disposição para uma conversa.\n\n"
            f"Atenciosamente,\n{name}\n{contact}\n")
    return subject, body


# ---------- envio ----------
def build_message(sender: str, sender_name: str, to: str, subject: str, body: str, attachment: Path | None) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = email.utils.formataddr((sender_name, sender)) if sender_name else sender
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = email.utils.formatdate(localtime=True)
    msg["Message-ID"] = email.utils.make_msgid(domain=(sender.split("@")[-1] or "localhost"))
    msg.set_content(body)
    if attachment and Path(attachment).exists():
        msg.add_attachment(Path(attachment).read_bytes(), maintype="application", subtype="pdf", filename=Path(attachment).name)
    return msg


def smtp_send(msg: EmailMessage, addr: str, pwd: str) -> None:
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as s:
        s.login(addr, pwd)
        s.send_message(msg)


def save_copy(msg: EmailMessage, job_id: str) -> Path:
    d = DATA_DIR / "email_apply" / date.today().isoformat()
    d.mkdir(parents=True, exist_ok=True)
    out = d / (re.sub(r"[^\w.-]+", "_", job_id) + ".eml")
    out.write_bytes(bytes(msg))
    return out


def recently_sent(db, addr: str, days: int) -> str | None:
    v = db.kv_get(f"email_sent:{addr.lower()}")
    if not v:
        return None
    try:
        when = datetime.fromisoformat(v)
    except ValueError:
        return None
    return v[:10] if datetime.now() - when < timedelta(days=days) else None


class EmailApplier(Applier):
    name = "email"
    # injetável nos testes
    send = staticmethod(smtp_send)

    def apply(self, ctx: ApplyContext, page, job) -> FlowResult:
        from . import inbox
        cfg = ctx.settings.email_apply
        own, pwd = inbox.credentials()
        to = find_apply_email(job.description, own=own)
        if not to:
            return FlowResult("failed", "e-mail de candidatura não encontrado no texto da vaga")
        if when := recently_sent(ctx.db, to, cfg.resend_days):
            return FlowResult("skipped", f"já enviei currículo para {to} em {when}")
        if not ctx.dry_run and (not own or not pwd):
            return FlowResult("needs_user", "falta GMAIL_APP_PASSWORD no .env para enviar currículo por e-mail")
        pdf = ctx.resume_path   # currículo adaptado à vaga (gera agora)
        if not pdf:
            return FlowResult("failed", "currículo falhou: não gerou o PDF")
        llm = getattr(ctx.qa, "llm", None)
        subject, body = compose(ctx.profile, job, llm=llm, personalize=cfg.personalize)
        sender_name = ((ctx.profile.get("personal") or {}).get("full_name") or "").strip()
        msg = build_message(own or "candidato@exemplo.com", sender_name, to, subject, body, pdf)
        copy = save_copy(msg, job.id)
        if ctx.dry_run:
            return FlowResult("dry_run", f"ensaio: e-mail para {to} salvo em {copy}")
        self.send(msg, own, pwd)
        ctx.db.kv_set(f"email_sent:{to}", datetime.now().isoformat(timespec="seconds"))
        return FlowResult("applied", f"currículo enviado por e-mail para {to}",
                          answers=[{"question": "e-mail", "answer": to}, {"question": "assunto", "answer": subject}])


# falhas do caminho pelo site que justificam tentar o e-mail citado na descrição
NO_PATH_RE = re.compile(r"bot[aã]o de candidatura n[aã]o encontrado|n[aã]o achei (o )?formul[aá]rio|n[aã]o achei bot[aã]o|"
                        r"site externo n[aã]o abriu|link para site da empresa n[aã]o encontrado|exige conta|sem link de candidatura|"
                        r"excedeu|mesma etapa", re.I)


def fallback_address(settings, job, reason: str | None) -> str | None:
    """E-mail para o plano B de uma vaga cujo caminho pelo site falhou (ou None)."""
    cfg = settings.email_apply
    if not (cfg.enabled and cfg.fallback_on_failure) or (job.apply_type or "") == "email":
        return None
    if not NO_PATH_RE.search(reason or ""):
        return None
    from . import inbox
    own, _ = inbox.credentials()
    return find_apply_email(job.description, own=own)
