"""Rendering of one pre-weld recommendation (all dynamic text escaped)."""

from __future__ import annotations

from typing import Any, List, Mapping, Optional, Sequence

import pandas as pd
import streamlit as st

from ui import advisor_format as fmt
from ui import markup
from ui.markup import esc


def _confidence_cell(confidence: Optional[str]) -> str:
    return (
        f'<span class="ndt-conf" title="Nivel de confianza del dato">'
        f"{fmt.confidence_marker(confidence)} {esc(fmt.confidence_label(confidence))}</span>"
    )


def _measure_row(label: str, measure: Optional[Mapping[str, Any]]) -> str:
    shown = esc(fmt.format_measure(measure))
    if fmt.is_missing(measure):
        value = f'<span class="ndt-missing">{shown}</span>'
        # A null value may still carry the confidence of its source (for example
        # "no preheat required" from the D1.1 table); without one it shows a dash.
        confidence_level = (measure or {}).get("confidence")
        confidence = _confidence_cell(confidence_level) if confidence_level else "—"
    else:
        note = (measure or {}).get("note")
        value = shown + (f"<small>{esc(note)}</small>" if note else "")
        confidence = _confidence_cell((measure or {}).get("confidence"))
    return f'<tr><td>{esc(label)}</td><td class="v">{value}</td><td>{confidence}</td></tr>'


def _text_row(label: str, text: Optional[str], missing: str = "Sin dato") -> str:
    value = esc(text) if text else f'<span class="ndt-missing">{esc(missing)}</span>'
    return f'<tr><td>{esc(label)}</td><td class="v">{value}</td><td>—</td></tr>'


def parameters_table(option: Mapping[str, Any]) -> str:
    params, preheat = option["parameters"], option["preheat"]
    gas_missing = "No aplica (SMAW)" if option.get("process") == "SMAW" else "Sin dato"
    rows = [
        _measure_row("Corriente de soldeo", params.get("amperage_a")),
        _measure_row("Voltaje", params.get("voltage_v")),
        _measure_row("Diámetro del consumible", params.get("diameter_mm")),
        _text_row("Tipo de corriente y polaridad", params.get("current")),
    ]
    if option.get("process") == "GMAW":
        rows.append(_text_row("Transferencia", params.get("transfer")))
    rows.append(_text_row("Gas de protección", params.get("shielding_gas"), gas_missing))
    rows.append(_text_row("Precalentamiento", fmt.PREHEAT_LABELS.get(preheat["status"], preheat["status"])))
    rows.append(_measure_row("Temperatura mínima de precalentamiento", preheat.get("minimum_c")))
    rows.append(_measure_row("Temperatura máxima entre pasadas", preheat.get("interpass_max_c")))
    for label, key in (
        ("Temperatura máxima de aplicación", "application_max_c"),
        ("Tiempo máximo de aplicación", "application_max_minutes"),
    ):
        if preheat.get(key):
            rows.append(_measure_row(label, preheat[key]))
    if preheat.get("category"):
        band = f" · {preheat['band']}" if preheat.get("band") else ""
        rows.append(_text_row("Categoría AWS D1.1", f"{preheat['category']}{band}"))
    return (
        '<table class="ndt-table"><thead><tr><th>Parámetro</th><th>Valor recomendado</th>'
        f'<th>Confianza</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'
    )


def primary_card(option: Mapping[str, Any]) -> str:
    process = fmt.PROCESS_LABELS.get(option["process"], option["process"])
    hydrogen = markup.chip("neutral", "Bajo hidrógeno") if option.get("low_hydrogen") else ""
    notes = list(option["parameters"].get("notes") or []) + list(option["preheat"].get("notes") or [])
    notes_html = (
        '<ul class="ndt-muted" style="margin:.5rem 0 0;padding-left:1.1rem;font-size:.85rem">'
        + "".join(f"<li>{esc(note)}</li>" for note in notes)
        + "</ul>"
        if notes
        else ""
    )
    return (
        '<div class="ndt-card">'
        f'<div class="ndt-title-row"><span class="big">{esc(option["designation"])}</span>'
        f'<span>{esc(process)}</span>{hydrogen}{_confidence_cell(option.get("confidence"))}</div>'
        f'<div class="ndt-muted" style="margin:.3rem 0 .6rem">{esc(option["rationale"])}</div>'
        f"{parameters_table(option)}{notes_html}</div>"
    )


def advice_html(items: Sequence[Mapping[str, Any]], sources: Sequence[Mapping[str, Any]]) -> str:
    rows: List[str] = []
    for item in fmt.sort_by_severity(items):
        tone = fmt.SEVERITY_TONE.get(item["severity"], "neutral")
        titles = [esc(s["title"]) for s in fmt.cited(sources, item.get("source_ids", []))]
        meta = f"Confianza: {fmt.confidence_marker(item.get('confidence'))} {esc(fmt.confidence_label(item.get('confidence')))}"
        if titles:
            meta += " · Fuentes: " + "; ".join(titles)
        rows.append(
            f'<div class="ndt-advice">{markup.chip(tone, fmt.severity_label(item["severity"]))}'
            f'<div><div>{esc(item["text"])}</div><div class="meta">{meta}</div></div></div>'
        )
    return "".join(rows)


def alternatives_frame(options: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Consumible": option["designation"],
                "Proceso": option["process"],
                "Bajo hidrógeno": "Sí" if option.get("low_hydrogen") else "No",
                "Corriente": fmt.format_measure(option["parameters"].get("amperage_a")),
                "Voltaje": fmt.format_measure(option["parameters"].get("voltage_v")),
                "Precalentamiento mínimo": fmt.format_measure(option["preheat"].get("minimum_c")),
                "Confianza": f"{fmt.confidence_marker(option.get('confidence'))} {fmt.confidence_label(option.get('confidence'))}",
            }
            for option in options
        ]
    )


def sources_html(sources: Sequence[Mapping[str, Any]]) -> str:
    items = []
    for source in sources:
        url = fmt.safe_url(source.get("url"))
        title = esc(source["title"])
        link = f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">{title}</a>' if url else title
        items.append(f"<li>{link}</li>")
    return f'<ul class="ndt-source">{"".join(items)}</ul>'


def render(result: Mapping[str, Any]) -> None:
    """Disclaimer and edition caveat are ALWAYS visible, never inside an expander."""
    if result.get("requires_qualified_wps"):
        st.markdown(
            markup.banner(
                "warn",
                "Requiere WPS calificado",
                "Esta recomendación es orientativa y no sustituye un WPS calificado.",
            ),
            unsafe_allow_html=True,
        )
    st.markdown(f'<div class="ndt-disclaimer">{esc(result["disclaimer"])}</div>', unsafe_allow_html=True)
    if result.get("edition_caveat"):
        st.markdown(
            f'<div class="ndt-disclaimer">{esc(result["edition_caveat"])}</div>', unsafe_allow_html=True
        )

    st.markdown("##### Consumible principal")
    st.markdown(primary_card(result["primary"]), unsafe_allow_html=True)

    if result.get("alternatives"):
        st.markdown("##### Alternativas")
        st.dataframe(alternatives_frame(result["alternatives"]), hide_index=True, width="stretch")

    sources = result.get("sources") or []
    if result.get("warnings"):
        st.markdown("##### Advertencias")
        st.markdown(advice_html(result["warnings"], sources), unsafe_allow_html=True)
    if result.get("process_advice"):
        st.markdown("##### Consejos de proceso")
        st.markdown(advice_html(result["process_advice"], sources), unsafe_allow_html=True)
    if sources:
        with st.expander(f"Fuentes citadas ({len(sources)})"):
            st.markdown(sources_html(sources), unsafe_allow_html=True)


__all__ = ["advice_html", "alternatives_frame", "parameters_table", "primary_card", "render", "sources_html"]
