"""Módulo 3 — Verificação e enriquecimento de referências (Isa Pietra)."""

from .verifier import NEEDS_REVIEW, NOT_FOUND, VERIFIED, save_results_json, summarize, verify_all, verify_record

__all__ = ["verify_all", "verify_record", "summarize", "save_results_json",
           "VERIFIED", "NEEDS_REVIEW", "NOT_FOUND"]
