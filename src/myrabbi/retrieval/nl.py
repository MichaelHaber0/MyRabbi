"""Natural-language retrieval over the existing FTS index (query-side only; nothing re-indexed).

Pipeline (each stage can be switched off through :class:`NLConfig` for ablation):

1. analysis          question type, requested authority, follow-up context, stopwords
2. concepts          each content word becomes a *concept*: itself + morphological variants that
                     occur in the index, curated terminology groups (spelling/EN/HE/Aramaic), and
                     transliteration-skeleton candidates (low trust, never the only evidence)
3. pooled candidates one bm25 OR-query over the whole index; candidates are split into scope sets
                     (verse text, commentary, mishnah, talmud, halacha, liturgy, other) and
                     weighted by question type, so a big commentary corpus cannot crowd out verses
4. concept coverage  candidates are re-scored by how much of the question's *concept weight* they
                     contain (plus phrase adjacency); bm25 rank only breaks ties
5. commentary links  a strong commentary hit also nominates its base verse (ref structure only)

RELEVANCE IS NOT AUTHORITY. Scores here rank passages by textual closeness to a question. They
never say a passage is correct, binding, applicable or more authoritative than another, and the
scope weights are retrieval-routing priors, not a ranking of authorities.
"""

from __future__ import annotations

import math
import re
import sqlite3
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

from myrabbi.hebrew.normalize import has_hebrew, search_form
from myrabbi.retrieval.analysis import _STOP, Analysis, QType, analyze
from myrabbi.retrieval.lexdb import LexDB
from myrabbi.retrieval.lexicon import Lexicon, default_lexicon
from myrabbi.retrieval.morph import english_variants, hebrew_variants, is_hebrew_token
from myrabbi.retrieval.translit import latin_keys

_COMM_REF = re.compile(r"^(?P<author>.+?) on (?P<base>.+):\d+$")


@dataclass(frozen=True)
class RankParams:
    """Scoring weights (tuned on the dev split only; see docs/RETRIEVAL_V2.md)."""

    w_cov: float = 0.75
    w_prior: float = 0.25
    w_bonus: float = 0.1
    prior_scale: float = 30.0
    route_floor: float = 0.7
    link_factor: float = 0.97
    base_factor: float = 0.9
    base_support: float = 0.08
    quote_pin: float = 1.0


@dataclass(frozen=True)
class NLConfig:
    stopwords: bool = True
    lexicon: bool = True
    morphology: bool = True
    translit: bool = True
    routing: bool = True
    coverage: bool = True
    phrase_bonus: bool = True
    commentary_base: bool = True
    followup: bool = True
    authority: bool = True
    quote_pin: bool = True
    quote_min_tokens: int = 5
    quote_min_share: float = 0.8
    per_scope_limit: int = 60
    pool: int = 2500
    max_terms: int = 140
    depth: int = 100
    params: RankParams = field(default_factory=RankParams)


@dataclass(frozen=True)
class Concept:
    label: str
    weight_terms: frozenset[str]  # what the user actually wrote (and its morphology): drives weight
    match_terms: frozenset[str]  # + curated/transliteration expansions: drives matching
    kind: str  # "token" | "lexicon"
    ctx: bool = False  # came from earlier conversation turns (down-weighted)
    weight: float = 1.0


@dataclass(frozen=True)
class Candidate:
    ref: str
    score: float
    coverage: float
    rowid: int
    scope: str
    work_id: str
    language: str
    matched: tuple[str, ...]
    via: str = "direct"  # "direct" | "commentary-base" | "authority-link"
    idx: int = 0  # position in the bm25 pool (0 = best)
    bonus: float = 0.0  # phrase-adjacency share


@dataclass(frozen=True)
class Raw:
    rowid: int
    ref: str
    set_name: str
    idx: int
    cov: float
    bonus: float
    matched: tuple[str, ...]
    work_id: str
    language: str
    quote: float = 0.0  # share of the query's token sequence found contiguously in the segment


@dataclass
class Gathered:
    analysis: Analysis
    concepts: list[Concept]
    raws: list[Raw]
    links: dict[str, list[tuple[int, str, str, str]]]
    ms: float


@dataclass(frozen=True)
class Evidence:
    """Retrieval-side evidence features for an *abstention gate* (not itself a gate)."""

    top_coverage: float
    top_score: float
    n_concepts: int
    n_matched_top: int
    margin: float


@dataclass
class NLResult:
    candidates: list[Candidate]
    concepts: list[Concept]
    analysis: Analysis
    evidence: Evidence
    timings_ms: dict[str, float] = field(default_factory=dict)

    def refs(self) -> list[str]:
        return [c.ref for c in self.candidates]


# routing priors per question type: scope-set -> weight (retrieval routing only)
_SETS: dict[str, tuple[str, ...]] = {
    "text": ("tanakh",),
    "tcomm": ("tanakh-comm", "midrash"),
    "mishnah": ("mishnah",),
    "talmud": ("talmud", "talmud-comm", "mishnah-comm"),
    "halacha": ("halacha", "halacha-comm", "responsa"),
    "liturgy": ("liturgy",),
    "other": ("kabbalah-chasidut", "mussar-philosophy", "other", "comm-other", "targum"),
}
META_GROUPS = frozenset({"gemara", "chumash", "tanakh", "halacha", "mishnah", "dinim"})
GENERIC_GROUPS = frozenset(
    {
        "chumash",
        "tanakh",
        "hakadosh-baruch-hu",
        "mitzvah",
        "dinim",
        "halacha",
        "tefillah",
        "issur",
        "mutar",
        "chayav",
        "patur",
    }
)
ROUTE_FLOOR = 0.7  # routing is a prior, never a filter
_ROUTES: dict[QType, dict[str, float]] = {
    QType.VERSE: {
        "text": 1.0,
        "tcomm": 0.8,
        "mishnah": 0.35,
        "talmud": 0.35,
        "halacha": 0.45,
        "liturgy": 0.3,
        "other": 0.2,
    },
    QType.GEMARA: {
        "talmud": 1.0,
        "mishnah": 1.0,
        "halacha": 0.55,
        "text": 0.45,
        "tcomm": 0.35,
        "other": 0.15,
    },
    QType.HALACHA: {
        "halacha": 1.0,
        "mishnah": 0.8,
        "talmud": 0.65,
        "text": 0.8,
        "tcomm": 0.45,
        "liturgy": 0.4,
        "other": 0.15,
    },
    QType.PRAYER_MINHAG: {
        "liturgy": 1.0,
        "halacha": 1.0,
        "talmud": 0.5,
        "mishnah": 0.55,
        "text": 0.55,
        "tcomm": 0.3,
        "other": 0.15,
    },
    QType.AUTHORITY: {"text": 0.8, "tcomm": 0.8, "halacha": 0.8, "talmud": 0.6, "mishnah": 0.6},
}


def _longest_run(q: list[str], doc: list[str]) -> int:
    """Length of the longest contiguous run of ``q`` tokens that appears in ``doc``."""
    best = 0
    prev = [0] * (len(doc) + 1)
    for qt in q:
        cur = [0] * (len(doc) + 1)
        for j, dt in enumerate(doc, 1):
            if dt == qt:
                cur[j] = prev[j - 1] + 1
                if cur[j] > best:
                    best = cur[j]
        prev = cur
    return best


def _merge(ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    out: list[list[int]] = []
    for lo, hi in sorted(ranges):
        if out and out[-1][1] + 1 >= lo:
            out[-1][1] = max(out[-1][1], hi)
        else:
            out.append([lo, hi])
    return [(a, b) for a, b in out]


class NLRetriever:
    def __init__(
        self,
        library_db: sqlite3.Connection,
        lexdb: LexDB,
        lexicon: Lexicon | None = None,
        config: NLConfig | None = None,
    ) -> None:
        self._db = library_db
        self._lex = lexdb
        self._lexicon = lexicon or default_lexicon()
        self.config = config or NLConfig()
        self._n_docs = max(1, lexdb.total_docs())
        self._df_cache: OrderedDict[str, int] = OrderedDict()

    def close(self) -> None:
        """Close both databases (the library connection is closed too)."""
        self._lex.close()
        self._db.close()

    # ---- vocabulary helpers ---------------------------------------------------------------

    def _df(self, terms: set[str]) -> dict[str, int]:
        out = {t: self._df_cache[t] for t in terms if t in self._df_cache}
        missing = [t for t in terms if t not in out]
        if missing:
            found = self._lex.df(missing)
            for t in missing:
                out[t] = found.get(t, 0)
                self._df_cache[t] = out[t]
            while len(self._df_cache) > 50_000:
                self._df_cache.popitem(last=False)
        return out

    def _weight(self, terms: frozenset[str]) -> float:
        total = sum(self._df(set(terms)).values())
        return float(min(12.0, max(0.7, math.log(1.0 + self._n_docs / (1.0 + total)))))

    # ---- concepts -------------------------------------------------------------------------

    def concepts(self, a: Analysis, cfg: NLConfig) -> list[Concept]:
        toks = list(a.content if cfg.stopwords else a.tokens)
        consumed: set[str] = set()
        out: list[Concept] = []

        def variants(tok: str) -> set[str]:
            if not cfg.morphology:
                return {tok}
            cand = hebrew_variants(tok) if is_hebrew_token(tok) else english_variants(tok)
            cand.add(tok)
            dfs = self._df(cand)
            ranked = sorted((t for t in cand if dfs[t] > 0), key=lambda t: -dfs[t])[:10]
            return {tok, *ranked}

        if cfg.lexicon:
            for g in self._lexicon.match(list(a.tokens)):
                if g.group_id in META_GROUPS:
                    continue
                trig = [t for t in toks if t in g.singles]
                for p in g.phrases:
                    padded = " " + " ".join(a.tokens) + " "
                    if " " + " ".join(p) + " " in padded:
                        trig.extend(p)
                trig = [t for t in dict.fromkeys(trig)]
                if not trig:
                    continue
                consumed.update(trig)
                wt: set[str] = set()
                for t in trig:
                    wt |= variants(t)
                members = {t for t in g.all_tokens() if t not in _STOP and len(t) > 1}
                for m in [t for t in members if has_hebrew(t)]:
                    members |= variants(m)
                wt_f = frozenset(wt)
                gw = 0.45 if g.group_id in GENERIC_GROUPS else 1.0
                out.append(
                    Concept(
                        g.group_id,
                        wt_f,
                        frozenset(wt | members),
                        "lexicon",
                        weight=gw * self._weight(wt_f),
                    )
                )
        for tok in toks:
            if tok in consumed:
                continue
            wt = variants(tok)
            mt = set(wt)
            if cfg.translit and not has_hebrew(tok) and tok.isascii() and len(tok) >= 4:
                dfs = self._df({tok})
                if dfs[tok] < 3000:
                    keys = latin_keys(tok)
                    for term, d in self._lex.by_key(keys, "H", 8):
                        if d >= 20 and term not in _STOP:
                            mt.add(term)
                    for term, d in self._lex.by_key(keys, "L", 6):
                        if d >= 3 and term not in _STOP:
                            mt.add(term)
            wf = frozenset(wt)
            out.append(Concept(tok, wf, frozenset(mt), "token", weight=self._weight(wf)))
        if cfg.followup and a.is_followup:
            have = {t for c in out for t in c.weight_terms}
            for tok in a.context_content:
                if tok in have:
                    continue
                wt = variants(tok)
                wf = frozenset(wt)
                out.append(Concept(tok, wf, wf, "token", ctx=True, weight=0.6 * self._weight(wf)))
        return out

    # ---- retrieval ------------------------------------------------------------------------

    @staticmethod
    def _fts_query(concepts: list[Concept], max_terms: int) -> str:
        seen: dict[str, None] = {}
        # original wording first, then expansions, so truncation drops the weakest terms
        for c in concepts:
            for t in sorted(c.weight_terms):
                seen[t] = None
        for c in concepts:
            for t in sorted(c.match_terms - c.weight_terms):
                seen[t] = None
        terms = list(seen)[:max_terms]
        return " OR ".join('"' + t.replace('"', "") + '"' for t in terms)

    def _pool(self, match: str, limit: int) -> list[tuple[int, float]]:
        sql = "SELECT rowid, bm25(fts) FROM fts WHERE fts MATCH ? ORDER BY bm25(fts) LIMIT ?"
        return [(r[0], r[1]) for r in self._db.execute(sql, (match, limit))]

    @staticmethod
    def _set_of(grp: str) -> str:
        kind = grp.split(":")[0]
        for name, kinds in _SETS.items():
            if kind in kinds:
                return name
        return "other"

    @staticmethod
    def _weights(a: Analysis, cfg: NLConfig, floor: float) -> dict[str, float]:
        if not cfg.routing:
            return {n: 1.0 for n in _SETS}
        weights: dict[str, float] = {n: floor for n in _SETS}
        for qt in a.qtypes:
            for name, w in _ROUTES[qt].items():
                weights[name] = max(weights[name], floor + (1.0 - floor) * w)
        return weights

    def gather(self, query: str, context: tuple[str, ...] = ()) -> Gathered:
        """Stage 1-3: analysis, concepts, pooled candidates with their ranking features.

        Everything expensive (FTS, text normalisation, link lookups) happens here once;
        :func:`rank` is cheap and parameterised, so weights can be tuned on a dev split offline.
        """
        cfg = self.config
        t0 = time.perf_counter()
        a = analyze(query, context if cfg.followup else ())
        concepts = self.concepts(a, cfg)
        if not concepts:
            return Gathered(a, [], [], {}, (time.perf_counter() - t0) * 1e3)
        match = self._fts_query(concepts, cfg.max_terms)
        total_w = sum(c.weight for c in concepts) or 1.0
        pairs = (
            [(a.content[i], a.content[i + 1]) for i in range(len(a.content) - 1)]
            if cfg.phrase_bonus
            else []
        )
        qtoks: list[str] = []
        if cfg.quote_pin:
            qtoks = search_form(query).split()
            if len(qtoks) < cfg.quote_min_tokens:
                qtoks = []
        per_set: dict[str, list[tuple[int, int]]] = {}
        for gidx, (rowid, _bm) in enumerate(self._pool(match, cfg.pool)):
            sc = self._lex.scope_of(rowid)
            if sc is None:
                continue
            per_set.setdefault(self._set_of(sc.grp), []).append((rowid, gidx))
            if (
                cfg.authority
                and a.authority_prefixes
                and sc.work_id.startswith(a.authority_prefixes)
            ):
                per_set.setdefault("authority", []).append((rowid, gidx))
        raws: list[Raw] = []
        for name, rows in per_set.items():
            for rowid, idx in rows[: cfg.per_scope_limit]:
                sc = self._lex.scope_of(rowid)
                row = self._db.execute(
                    "SELECT ref, text FROM segments WHERE rowid=?", (rowid,)
                ).fetchone()
                if sc is None or row is None:
                    continue
                cov, bonus, quote = 0.0, 0.0, 0.0
                matched: tuple[str, ...] = ()
                if cfg.coverage or qtoks:
                    doc = search_form(row[1]).split()
                    if qtoks:
                        quote = _longest_run(qtoks, doc) / len(qtoks)
                if cfg.coverage:
                    dset = set(doc)
                    got = [c for c in concepts if c.match_terms & dset]
                    cov = sum(c.weight for c in got) / total_w
                    if pairs:
                        padded = " " + " ".join(doc) + " "
                        bonus = sum(1 for x, y in pairs if f" {x} {y} " in padded) / len(pairs)
                    matched = tuple(c.label for c in got)
                raws.append(
                    Raw(
                        rowid,
                        row[0],
                        name,
                        idx,
                        cov,
                        bonus,
                        matched,
                        sc.work_id,
                        sc.language,
                        quote,
                    )
                )
        links: dict[str, list[tuple[int, str, str, str]]] = {}
        if cfg.authority and a.authority_prefixes:
            direct = [r for r in raws if _COMM_REF.match(r.ref) is None]
            direct.sort(key=lambda r: (r.idx, r.ref))
            for r in direct[:8]:
                for pre in a.authority_prefixes:
                    if not pre.endswith(" on "):
                        continue
                    lo = f"{pre}{r.ref}:"
                    hi = lo[:-1] + ";"
                    found = self._db.execute(
                        "SELECT rowid, ref FROM segments WHERE ref >= ? AND ref < ? LIMIT 12",
                        (lo, hi),
                    ).fetchall()
                    for rowid, ref in found:
                        sc = self._lex.scope_of(rowid)
                        if sc is not None:
                            links.setdefault(r.ref, []).append(
                                (rowid, ref, sc.work_id, sc.language)
                            )
        return Gathered(a, concepts, raws, links, (time.perf_counter() - t0) * 1e3)

    def rank(self, g: Gathered, p: RankParams | None = None) -> NLResult:
        """Stage 4-5: weighted concept-coverage scoring, authority links, commentary support."""
        cfg = self.config
        p = p or cfg.params
        t0 = time.perf_counter()
        if not g.concepts:
            return NLResult([], [], g.analysis, Evidence(0.0, 0.0, 0, 0, 0.0), {"total": g.ms})
        weights = self._weights(g.analysis, cfg, p.route_floor)
        by_ref: dict[str, Candidate] = {}
        for r in g.raws:
            w = weights.get(r.set_name, 0.0 if r.set_name != "authority" else 1.0)
            if w <= 0.0:
                continue
            prior = 1.0 / (1.0 + r.idx / p.prior_scale)
            if cfg.coverage:
                score = (p.w_cov * r.cov + p.w_prior * prior + p.w_bonus * r.bonus) * w
            else:
                score = prior * w
            if cfg.quote_pin and r.quote >= cfg.quote_min_share:
                score += p.quote_pin * r.quote  # a near-verbatim quotation of the question
            cand = Candidate(
                r.ref,
                score,
                r.cov,
                r.rowid,
                r.set_name,
                r.work_id,
                r.language,
                r.matched,
                "direct",
                r.idx,
                r.bonus,
            )
            old = by_ref.get(cand.ref)
            if old is None or cand.score > old.score:
                by_ref[cand.ref] = cand
        for base, items in g.links.items():
            b = by_ref.get(base)
            if b is None:
                continue
            for rowid, ref, work_id, lang in items:
                if ref not in by_ref:
                    by_ref[ref] = Candidate(
                        ref,
                        b.score * p.link_factor,
                        b.coverage,
                        rowid,
                        "authority",
                        work_id,
                        lang,
                        b.matched,
                        "authority-link",
                        b.idx,
                        0.0,
                    )
        if cfg.commentary_base:
            support: dict[str, list[Candidate]] = {}
            for c in by_ref.values():
                m = _COMM_REF.match(c.ref)
                if m:
                    support.setdefault(m.group("base"), []).append(c)
            for base, cs in support.items():
                best = max(cs, key=lambda c: c.score)
                boost = best.score * p.base_factor + p.base_support * min(3, len(cs) - 1)
                prev = by_ref.get(base)
                if prev is None:
                    by_ref[base] = Candidate(
                        base,
                        boost,
                        best.coverage,
                        best.rowid,
                        best.scope,
                        best.work_id,
                        best.language,
                        best.matched,
                        "commentary-base",
                        best.idx,
                        0.0,
                    )
                elif boost > prev.score:
                    by_ref[base] = Candidate(
                        base,
                        boost,
                        prev.coverage,
                        prev.rowid,
                        prev.scope,
                        prev.work_id,
                        prev.language,
                        prev.matched,
                        "commentary-base",
                        prev.idx,
                        prev.bonus,
                    )
        ranked = sorted(by_ref.values(), key=lambda c: (-c.score, c.ref))[: cfg.depth]
        top = ranked[:5]
        ev = Evidence(
            top_coverage=max((c.coverage for c in top), default=0.0),
            top_score=ranked[0].score if ranked else 0.0,
            n_concepts=len(g.concepts),
            n_matched_top=len(ranked[0].matched) if ranked else 0,
            margin=(ranked[0].score - ranked[5].score) if len(ranked) > 5 else 0.0,
        )
        rank_ms = (time.perf_counter() - t0) * 1e3
        return NLResult(
            ranked,
            g.concepts,
            g.analysis,
            ev,
            {"gather": g.ms, "rank": rank_ms, "total": g.ms + rank_ms},
        )

    def search(self, query: str, context: tuple[str, ...] = ()) -> NLResult:
        return self.rank(self.gather(query, context))


def open_nl_retriever(
    library: Path, lexdb_path: Path, config: NLConfig | None = None
) -> NLRetriever:
    """Convenience constructor: library DB read-only/immutable plus the side lexicon DB."""
    conn = sqlite3.connect(f"file:{library}?mode=ro&immutable=1", uri=True, check_same_thread=False)
    return NLRetriever(conn, LexDB(lexdb_path), config=config)
