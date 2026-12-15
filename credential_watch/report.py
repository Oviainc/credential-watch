"""Outputs: the dated exposure register (Markdown + JSON)
and the reset chase list draft (Markdown) for one firm.

Every fact in these files comes from the watchlist, the
corpus exports, the resets file, or the arithmetic in
analyze.py. A value the input does not contain is rendered
as "unknown", never filled in. The register carries
credential types only: no credential value exists anywhere
in the inputs, and none appears here. The chase list is a
draft for one human approval: nothing in it is sent anywhere,
and the register states on its face that password policy,
account and staffing decisions stay with the firm.
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import date
from pathlib import Path

from .analyze import Exposure, FirmReport

STAGE_ACTIONS = {
    1: "Alert the person today: name the source, the date "
       "first seen and the credential type exposed, and ask "
       "for a password reset plus a fresh second factor.",
    2: "Chase the unconfirmed reset: second notice to the "
       "person, with the firm's named contact copied.",
    3: "Escalate to the firm's named contact: the exposure "
       "is a week old and the reset is still unconfirmed.",
    4: "Critical: raise it with the firm's decision maker "
       "the same day. The account stays exposed until the "
       "reset and the fresh second factor are confirmed.",
}

FORMER_ACTION = ("Former-staff address: no reset chase "
                 "applies. Ask the firm to close the account "
                 "and retire the address, then confirm the "
                 "closure for the register.")


def slugify(name: str) -> str:
    decomposed = unicodedata.normalize("NFKD", name)
    plain = "".join(ch for ch in decomposed
                    if not unicodedata.combining(ch))
    slug = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")
    return slug or "firm"


def _date(value: date | None) -> str:
    return value.isoformat() if value else "unknown"


def _days(value: int | None) -> str:
    return "unknown" if value is None else str(value)


def _exposure_dict(exposure: Exposure) -> dict:
    stage = exposure.stage()
    reset = exposure.reset
    return {
        "address": exposure.watch.address,
        "person_name": exposure.watch.person_name,
        "role": exposure.watch.role,
        "status": exposure.watch.status,
        "sources": exposure.sources,
        "source_count": len(exposure.sources),
        "multi_source": exposure.multi_source,
        "credential_types": exposure.credential_types,
        "entries": len(exposure.entries),
        "first_seen": exposure.first_seen.isoformat()
        if exposure.first_seen else None,
        "reset_confirmed_date": reset.reset_confirmed_date
        .isoformat() if reset and reset.reset_confirmed_date
        else None,
        "second_factor_confirmed_date":
            reset.second_factor_confirmed_date.isoformat()
            if reset and reset.second_factor_confirmed_date
            else None,
        "closed": exposure.closed,
        "close_date": exposure.close_date.isoformat()
        if exposure.close_date else None,
        "days_open": exposure.days_open(),
        "stage": stage[0] if stage else None,
        "stage_label": stage[1] if stage else None,
    }


def _exposure_line(exposure: Exposure) -> str:
    watch = exposure.watch
    stage = exposure.stage()
    parts = [
        f"{watch.address}",
        f"{watch.person_name or 'no name on file'}",
        f"sources: {', '.join(exposure.sources)}",
        f"first seen {_date(exposure.first_seen)}",
        "types: " + (", ".join(exposure.credential_types)
                     or "none named"),
    ]
    if exposure.multi_source:
        parts.append("ESCALATED: more than one source")
    if exposure.closed:
        parts.append(f"closed {_date(exposure.close_date)} "
                     f"after {_days(exposure.days_open())} "
                     f"day(s) open")
    else:
        parts.append(f"{_days(exposure.days_open())} day(s) "
                     f"open")
        if stage:
            parts.append(f"stage {stage[0]} ({stage[1]})")
        if exposure.reset_confirmed:
            parts.append("reset confirmed, second factor "
                         "still outstanding")
    return " · ".join(parts)


def register_dict(report: FirmReport, run_date: date) -> dict:
    return {
        "firm": report.firm,
        "register_date": run_date.isoformat(),
        "addresses_under_watch": {
            "total": len(report.watchlist),
            "active": report.active_count(),
            "former": report.former_count(),
        },
        "watchlist": [
            {"address": w.address, "person_name": w.person_name,
             "role": w.role, "status": w.status,
             "enrolled_date": w.enrolled_date.isoformat()
             if w.enrolled_date else None}
            for w in report.watchlist
        ],
        "exposures": {
            "opened": len(report.exposures),
            "open": len(report.open_exposures()),
            "closed": len(report.closed_exposures()),
            "resets_confirmed": report.resets_confirmed(),
            "multi_source": len(report.multi_source_exposures()),
            "former_staff": len(
                report.former_staff_exposures()),
        },
        "open_exposures": [
            _exposure_dict(e) for e in report.open_exposures()
        ],
        "closed_exposures": [
            _exposure_dict(e) for e in report.closed_exposures()
        ],
        "former_staff_exposures": [
            _exposure_dict(e)
            for e in report.former_staff_exposures()
        ],
        "unrecognised_status_addresses": [
            {"address": w.address, "status": w.status}
            for w in report.unrecognised_entries()
        ],
    }


def register_markdown(report: FirmReport, run_date: date) -> str:
    data = register_dict(report, run_date)
    watched = data["addresses_under_watch"]
    totals = data["exposures"]
    lines = [
        f"# Exposure register: {report.firm}",
        f"Dated: {run_date.isoformat()} · Addresses under "
        f"watch: {watched['total']} ({watched['active']} "
        f"active, {watched['former']} former)",
        "",
        "## Exposures",
        f"- Opened: {totals['opened']} · Open now: "
        f"{totals['open']} · Closed: {totals['closed']}",
        f"- Resets confirmed: {totals['resets_confirmed']}",
        f"- Escalated (more than one source): "
        f"{totals['multi_source']}",
        "",
        "## Open exposures",
    ]
    if not report.open_exposures():
        lines.append("- No open exposures in this run.")
    for exposure in report.open_exposures():
        lines.append(f"- {_exposure_line(exposure)}")

    lines += ["", "## Closed exposures"]
    if not report.closed_exposures():
        lines.append("- No closed exposures in this run.")
    for exposure in report.closed_exposures():
        lines.append(f"- {_exposure_line(exposure)}")

    lines += ["", "## Former-staff addresses still appearing"]
    if not report.former_staff_exposures():
        lines.append("- No former-staff address appears in "
                     "the corpus in this run.")
    for exposure in report.former_staff_exposures():
        lines.append(f"- {_exposure_line(exposure)} · listed "
                     f"for closure")

    lines += ["", "## Addresses under watch"]
    if not report.watchlist:
        lines.append("- No addresses on the watchlist for "
                     "this firm.")
    for entry in report.watchlist:
        lines.append(
            f"- {entry.address} · "
            f"{entry.person_name or 'no name on file'} · "
            f"{entry.role or 'no role on file'} · status "
            f"{entry.status or 'blank'} · enrolled "
            f"{_date(entry.enrolled_date)}")
    if data["unrecognised_status_addresses"]:
        lines.append("")
        lines.append("## Status not recognised")
        lines.append("These addresses carry a status outside "
                     "the documented list (active, former). "
                     "They stay under watch and keep being "
                     "matched, counted as neither active nor "
                     "former, until the source is corrected:")
        for row in data["unrecognised_status_addresses"]:
            lines.append(f"- {row['address']} · status "
                         f"\"{row['status'] or 'blank'}\"")
    lines += ["",
              "Register rule: one exposure per address, so an "
              "address is never chased twice for the same "
              "leak set. An exposure closes only when a reset "
              "and a fresh second factor are both confirmed. "
              "This register carries credential types only; "
              "no credential value exists in the inputs and "
              "none appears here. Password policy, account "
              "and staffing decisions stay with the firm, "
              "never with the register."]
    return "\n".join(lines) + "\n"


def chase_markdown(report: FirmReport, run_date: date) -> str:
    open_exposures = sorted(
        report.open_exposures(),
        key=lambda e: (-(e.stage()[0] if e.stage() else 0),
                       -(e.days_open() or 0),
                       e.watch.key))
    lines = [
        f"# Reset chase list (draft): {report.firm}",
        f"Dated: {run_date.isoformat()} · Internal draft for "
        f"one human approval · Open exposures: "
        f"{len(open_exposures)}",
        "",
        "One entry per open exposure. Tick the box to approve "
        "the chase; nothing on this list has been sent "
        "anywhere, and no alert leaves without the firm's "
        "own approval.",
        "",
    ]
    if not open_exposures:
        lines.append("- No chases: no open exposures in this "
                     "run.")
    for exposure in open_exposures:
        watch = exposure.watch
        stage = exposure.stage()
        lines.append(
            f"- [ ] **{watch.address}** · "
            f"{watch.person_name or 'no name on file'} · "
            f"sources: {', '.join(exposure.sources)} · "
            f"first seen {_date(exposure.first_seen)} · "
            f"{_days(exposure.days_open())} day(s) open · "
            f"stage {stage[0]}: {stage[1]}"
            + (" · ESCALATED: more than one source"
               if exposure.multi_source else ""))
        if watch.is_former:
            lines.append(f"  - Action: {FORMER_ACTION}")
        else:
            lines.append(f"  - Action: {STAGE_ACTIONS[stage[0]]}")
    lines += [
        "",
        "Suggested wording (EN): \"A breach source has "
        "published credentials associated with this address; "
        "the source, the date first seen and the credential "
        "type exposed are named in the register. Please reset "
        "the password on every account where it was used, "
        "confirm a fresh second factor, and reply so the "
        "reset can be registered and the exposure closed.\"",
        "",
        "---",
        "",
        "## Section en français: brouillon interne",
        "",
        f"Liste de relance des réinitialisations pour "
        f"{report.firm}, en date du {run_date.isoformat()}. "
        f"Chaque adresse ci-dessus figure dans une source de "
        f"fuite et sa réinitialisation n'est pas encore "
        f"confirmée avec un second facteur neuf. Formulation "
        f"suggérée (FR) : « Une source de fuite a publié des "
        f"identifiants associés à cette adresse; la source, "
        f"la date de première apparition et le type "
        f"d'identifiant exposé sont nommés dans le registre. "
        f"Merci de réinitialiser le mot de passe sur chaque "
        f"compte où il servait, de confirmer un second "
        f"facteur neuf, et de répondre afin que la "
        f"réinitialisation soit inscrite et l'exposition "
        f"fermée. » Ce document est un brouillon interne; "
        f"rien n'a été envoyé.",
        "",
        "---",
        "",
        "## Sección en español: borrador interno",
        "",
        f"Lista de seguimiento de restablecimientos para "
        f"{report.firm}, con fecha de "
        f"{run_date.isoformat()}. Cada dirección anterior "
        f"aparece en una fuente de filtración y su "
        f"restablecimiento aún no está confirmado con un "
        f"segundo factor nuevo. Formulación sugerida (ES): "
        f"«Una fuente de filtración ha publicado credenciales "
        f"asociadas a esta dirección; la fuente, la fecha de "
        f"primera aparición y el tipo de credencial expuesto "
        f"constan en el registro. Restablezca la contraseña "
        f"en cada cuenta donde se usaba, confirme un segundo "
        f"factor nuevo y responda para que el "
        f"restablecimiento quede registrado y la exposición "
        f"se cierre.» Este documento es un borrador interno; "
        f"nada se ha enviado.",
    ]
    return "\n".join(lines) + "\n"


def write_outputs(report: FirmReport, out_dir: Path,
                  run_date: date) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = slugify(report.firm)
    stamp = run_date.isoformat()
    paths = []
    md = out_dir / f"register-{slug}-{stamp}.md"
    md.write_text(register_markdown(report, run_date),
                  encoding="utf-8")
    paths.append(md)
    js = out_dir / f"register-{slug}-{stamp}.json"
    js.write_text(json.dumps(register_dict(report, run_date),
                             indent=2, ensure_ascii=False),
                  encoding="utf-8")
    paths.append(js)
    chase = out_dir / f"chase-{slug}-{stamp}.md"
    chase.write_text(chase_markdown(report, run_date),
                     encoding="utf-8")
    paths.append(chase)
    return paths
