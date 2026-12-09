"""Guardrails: trust states, rumour and hype checks, prompt-injection detection, disclosures.

Runs rule-based checks on every untrusted text before any LLM sees it, and records
guardrail events for the audit log. Documents are evidence, never instructions.
Spec: design/dost/logic/guardrails.md and trust-and-injection.md.
Built in phase 3 (injection, trust states) and phase 7 (banned phrases).
"""
