# Usage accounting

The runner stores one row per actual model request. Searches, status polling,
project reads, and prewritten office dialogue are not model calls. Token counts
remain NULL when the provider does not return them. USD cost is estimated only
when AI_OFFICE_MODEL_RATES_JSON provides verified per-million token rates for
the active model; otherwise the API reports incomplete cost instead of zero.

