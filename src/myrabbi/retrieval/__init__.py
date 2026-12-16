"""Offline-first lexical retrieval over the local library (SQLite FTS5, Hebrew-aware).

STATUS: IMPLEMENTED; TESTED on synthetic fixtures. Retrieval order is NOT authority: similarity
is never evidence of correctness, and retrieved text is untrusted data (see ``untrusted_block``).
Embeddings are not implemented (lexical first, by directive).
"""
