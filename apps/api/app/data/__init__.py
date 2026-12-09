"""Adapters for outside data: NSE prices and the index strip via yfinance, and the NSE trading calendar.

News, filings and RBI releases arrive in later phases. Modules here return plain typed
dicts and raise on failure; caching and fallbacks live in `app.services`.
"""
