"""Render methodological explanations once, at the end of the current view.

The collector is request/context-local: no persisted or shared account notes.
Warnings, risk states, missing data and actual source dates are rendered by
the calling view and are not routed through this collector.
"""
from contextlib import contextmanager
from contextvars import ContextVar

import streamlit as st

_notes = ContextVar("trading_desk_methodology_notes", default=None)


def methodology_note(text):
    """Defer explanatory prose to the footer, without changing its meaning."""
    notes = _notes.get()
    text = str(text).strip()
    if not text:
        return
    if notes is None:
        st.caption(text)
    elif text not in notes:
        notes.append(text)


@contextmanager
def methodology_footer():
    """Single compact, closed-by-default footer for the selected page."""
    notes = []
    token = _notes.set(notes)
    try:
        yield
        with st.container(key="td_methodology"):
            with st.expander("Note metodologiche e limiti", expanded=False):
                for note in notes:
                    st.caption(note)
                st.caption("RESEARCH_ONLY · Nessun ordine automatico.")
    finally:
        _notes.reset(token)
