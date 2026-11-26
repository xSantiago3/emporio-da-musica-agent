"""Horário de funcionamento (§2 do manual): a loja está aberta agora? Quando reabre?"""

from __future__ import annotations

from datetime import datetime, time, timedelta

import holidays

# weekday() -> (abre, fecha); None = fechado
HORARIOS: dict[int, tuple[time, time] | None] = {
    0: (time(9), time(18)),
    1: (time(9), time(18)),
    2: (time(9), time(18)),
    3: (time(9), time(18)),
    4: (time(9), time(18)),
    5: (time(9), time(13)),
    6: None,
}
DIAS = [
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
]


def _feriado(dt: datetime) -> str | None:
    # Feriados nacionais + estaduais de MS. Feriados municipais não estão cobertos.
    return holidays.Brazil(subdiv="MS", years=dt.year).get(dt.date())


def _expediente(dt: datetime) -> tuple[time, time] | None:
    if _feriado(dt):
        return None
    return HORARIOS[dt.weekday()]


def status_loja(agora: datetime) -> dict:
    exp = _expediente(agora)
    aberta = bool(exp and exp[0] <= agora.time() < exp[1])
    feriado = _feriado(agora)
    status: dict = {
        "agora": f"{DIAS[agora.weekday()]}, {agora:%d/%m/%Y %H:%M}",
        "loja_aberta": aberta,
    }
    if feriado:
        status["feriado_hoje"] = feriado
    if aberta:
        status["fecha_hoje_as"] = exp[1].strftime("%H:%M")  # type: ignore[index]
        return status
    # Procura a próxima abertura nos próximos 10 dias.
    for d in range(0, 10):
        dia = agora + timedelta(days=d)
        exp_dia = _expediente(dia)
        if not exp_dia:
            continue
        abertura = dia.replace(hour=exp_dia[0].hour, minute=0, second=0, microsecond=0)
        if abertura > agora:
            quando = "hoje" if d == 0 else ("amanhã" if d == 1 else DIAS[abertura.weekday()])
            status["proxima_abertura"] = f"{quando} ({abertura:%d/%m}) às {abertura:%H:%M}"
            break
    return status
