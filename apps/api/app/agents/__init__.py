"""Agents: the research pipeline (Researcher, Bull, Bear, Skeptic, Verifier, Judge, Explainer).

Owns prompting, debate orchestration and turning the Judge's verdict into a forecast.
Calls the LLM chosen in `app.core.config`; reads sources through `citations`, never raw web text.
Spec: design/dost/logic/pipeline.md and forecast-and-calibration.md. Built in phase 1 (Explainer: phase 6).
"""
