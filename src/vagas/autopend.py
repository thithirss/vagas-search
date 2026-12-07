"""Pendências de formulário respondidas pela IA (3/12, pedido do usuário: "na dúvida consulte a IA… o princípio é não
perder nenhuma aplicação").

A cada volta do `vagas run` (e em `vagas pendencias-ia`): para cada pergunta aberta de uma vaga parada em
`pending_question`, pede a resposta ao mesmo motor das candidaturas (regra → banco → IA) aceitando qualquer confiança;
se a IA ainda assim marcar como pendente, usa a resposta que ela sugeriu. A resposta vai para o banco (fonte "llm"),
a pendência fecha e a vaga volta para a fila com as tentativas zeradas. Continua com a pessoa:
- dado pessoal/documento (`llm.always_ask_topics`, CPF, endereço, banco) e rótulos genéricos ("Digite sua resposta aqui"),
  que só fazem sentido vendo a página;
- avisos (login, conta em portal), que não são pergunta.
Pergunta de rádio cujas "opções" são o próprio enunciado (bug de leitura corrigido em 27/11) só fecha e a vaga volta:
o formulário é lido de novo na próxima tentativa.
"""
from __future__ import annotations

import json
import re
from datetime import datetime

from rich.console import Console

from .qa import FieldQ, NeedsUserInput

console = Console()

GENERIC_RE = re.compile(r"^(digite|escreva|insira|informe|preencha)\b.{0,30}(resposta|aqui)|^(sua )?resposta\b|^(enter|type) (text|here)|^selecionar$|^type here", re.I)
PERSONAL_RE = re.compile(r"\b(cpf|rg|cnpj|passaporte|cep|endere[cç]o|rua|bairro|banco|ag[eê]ncia|conta corrente|pis|nis|"
                         r"t[ií]tulo de eleitor|carteira de trabalho|ctps|senha|password|your name|nome completo|nascimento|birth|"
                         r"habilita[cç][aã]o|cnh|ve[ií]culo|telefone|phone|celular|whatsapp|e-?mail|pronomes?)\b|\+\d", re.I)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip().casefold()


def _malformed(question: str, options: list[str]) -> bool:
    """Rádio lido errado: todas as opções são o próprio enunciado (bug corrigido em 27/11); ou pergunta que é repetição
    de um erro anterior, que o formulário mostra de novo na próxima tentativa."""
    q = _norm(question)
    return (bool(options) and all(_norm(o) == q for o in options)) or "(erro anterior" in q


def candidates(db, limit: int = 40) -> list[dict]:
    from .dashboard import is_note
    rows = db.conn.execute(
        "SELECT p.id, p.job_id, p.question, p.field_type, p.options, p.suggested FROM pending_questions p "
        "JOIN jobs j ON j.id=p.job_id WHERE p.answered_at IS NULL AND j.status='pending_question' "
        "ORDER BY p.created_at DESC LIMIT ?", (limit * 3,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        if is_note(d["question"], d["field_type"]):
            continue
        try:
            d["options"] = json.loads(d["options"] or "[]")
        except ValueError:
            d["options"] = []
        out.append(d)
    return out[:limit]


def _close(db, pid: int, answer: str) -> None:
    db.conn.execute("UPDATE pending_questions SET answer=?, answered_at=? WHERE id=?", (answer, _now(), pid))


def _requeue_if_free(db, job_id: str) -> bool:
    cur = db.conn.execute(
        "UPDATE jobs SET status='queued', reason='voltou: pendência respondida pela IA', attempts=0, updated_at=? "
        "WHERE id=? AND status='pending_question' "
        "AND NOT EXISTS (SELECT 1 FROM pending_questions p WHERE p.job_id=jobs.id AND p.answered_at IS NULL)", (_now(), job_id))
    return cur.rowcount > 0


def resolve(db, qa, limit: int = 40) -> dict:
    """Responde até `limit` perguntas pendentes (`qa` = QAEngine da leva). Devolve contagens para o log."""
    stats = {"respondidas": 0, "relidas": 0, "com_voce": 0, "vagas_de_volta": 0}
    touched: set[str] = set()
    old_conf, old_inter = qa.cfg.min_answer_confidence, qa.interactive
    qa.interactive = False
    try:
        qa.cfg.min_answer_confidence = 0.0   # aceita o melhor palpite da IA; antes 0.6 virava pendência
        for p in candidates(db, limit):
            q, opts = p["question"] or "", p["options"]
            if _malformed(q, opts):
                _close(db, p["id"], "opções lidas errado (corrigido 27/11): o bot lê o formulário de novo")
                stats["relidas"] += 1; touched.add(p["job_id"])
                continue
            if GENERIC_RE.search(q.strip()) or PERSONAL_RE.search(q):
                stats["com_voce"] += 1
                continue
            job = db.get_job(p["job_id"])
            if job is None:
                continue
            f = FieldQ(id=f"pend{p['id']}", label=q, kind=p["field_type"] or "text", options=opts, required=True)
            value = None
            try:
                ans = qa.answer_batch([f], job, skip_optional=False).get(f.id)
                value = ans.value if ans and ans.source != "skip" else None
            except NeedsUserInput:
                row = db.conn.execute("SELECT suggested FROM pending_questions WHERE id=?", (p["id"],)).fetchone()
                # o palpite da IA só vale em pergunta de opções (tem de casar uma); em texto livre vinha instrução
                value = ((row[0] if row else "") or (p.get("suggested") or "")) if opts else None
            except Exception as e:   # IA fora do ar / sem orçamento: tenta na próxima volta
                console.print(f"[yellow]  pendência {p['id']}: IA indisponível ({type(e).__name__})[/]")
                break
            if value in (None, "", []):
                stats["com_voce"] += 1
                continue
            if f.kind in ("select", "radio", "combobox") and opts:
                value = qa._match_option(value, opts)
                if value not in opts:
                    stats["com_voce"] += 1
                    continue
            shown = ", ".join(value) if isinstance(value, list) else str(value)
            if _norm(shown) == _norm(q):   # devolveu o próprio enunciado
                stats["com_voce"] += 1
                continue
            try:
                qa.bank.add(q, value, "llm", "", opts)
            except Exception:
                pass
            _close(db, p["id"], f"IA: {shown[:300]}")
            stats["respondidas"] += 1
            touched.add(p["job_id"])
    finally:
        qa.cfg.min_answer_confidence, qa.interactive = old_conf, old_inter
    for jid in touched:
        stats["vagas_de_volta"] += _requeue_if_free(db, jid)
    if stats["respondidas"] or stats["relidas"]:
        db.log("info", f"pendências pela IA: {stats}", None)
    return stats
