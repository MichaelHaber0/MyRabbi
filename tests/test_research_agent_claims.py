"""Claim verification (stage 17): a draft survives only if every quote and ref in it is real."""

from __future__ import annotations

from myrabbi.citations import Citation, CitationResult
from myrabbi.research import ModelSet, ReleaseCategory
from myrabbi.research.claims import quoted_strings, verify_draft
from myrabbi.research.model import DossierPassage
from myrabbi.research.model_roles import DraftOutput, FakeDraftExplainer
from tests.research_agent_helpers import VT, Env

TEXT = "synthetic widgets are discussed here first"


def _p(ref: str = "Synth 1:1", text: str = TEXT, license: str = "Public Domain") -> DossierPassage:
    return DossierPassage(ref=ref, version_title=VT, language="en", license=license, text=text)


def _v(draft: DraftOutput, *passages: DossierPassage, **kw: object):  # type: ignore[no-untyped-def]
    return verify_draft(draft, passages or (_p(),), model_id="m", **kw)  # type: ignore[arg-type]


def test_quoted_strings_are_extracted_in_every_quote_style() -> None:
    qs = quoted_strings('a “curly one” b "straight one" c «guillemets» d')
    assert qs == ["curly one", "straight one", "guillemets"]


def test_a_real_quote_and_a_real_ref_survive() -> None:
    d = DraftOutput(
        "The passage says “synthetic widgets are discussed” (Synth 1:1).",
        (Citation(ref="Synth 1:1", version_title=VT, quote="widgets are discussed"),),
    )
    v = _v(d)
    assert v.verified and not v.dropped and v.reasons == ()
    assert v.draft_sha256 and v.n_quotes_checked == 1


def test_a_hallucinated_quote_drops_the_draft() -> None:
    v = _v(DraftOutput("It says “synthetic widgets are forbidden always”."))
    assert v.dropped and "quote-not-in-any-passage" in v.reasons
    assert v.draft_sha256 is None


def test_a_fabricated_citation_ref_drops_the_draft() -> None:
    d = DraftOutput("see this", (Citation(ref="Synth 9:9", version_title=VT, quote="widgets"),))
    v = _v(d)
    assert v.dropped and "cited-ref-not-in-dossier" in v.reasons


def test_a_real_quote_cited_to_the_wrong_passage_drops_the_draft() -> None:
    other = _p("Synth 1:2", "a different passage entirely")
    d = DraftOutput("see this", (Citation(ref="Synth 1:2", version_title=VT, quote="widgets"),))
    v = _v(d, _p(), other)
    assert v.dropped and "citation-quote-not-in-cited-passage" in v.reasons


def test_a_wrong_edition_in_the_citation_drops_the_draft() -> None:
    d = DraftOutput("x", (Citation(ref="Synth 1:1", version_title="Other Ed", quote="widgets"),))
    assert "cited-ref-not-in-dossier" in _v(d).reasons


def test_a_reference_mentioned_in_prose_but_absent_from_the_dossier_drops_it() -> None:
    v = _v(DraftOutput("As Berakhot 99a states, synthetic widgets matter. “synthetic widgets”"))
    assert v.dropped and "ref-in-text-not-in-dossier" in v.reasons


def test_a_reference_mentioned_in_prose_that_exists_passes() -> None:
    v = _v(DraftOutput("According to Synth 1:1 the matter is raised."))
    assert v.verified


def test_a_draft_with_no_verifiable_anchor_is_dropped() -> None:
    v = _v(DraftOutput("Widgets are fine and everyone agrees."))
    assert v.dropped and "no-verifiable-anchor" in v.reasons


def test_an_empty_draft_is_dropped() -> None:
    assert "empty-draft" in _v(DraftOutput("   ")).reasons


def test_quotes_match_after_the_documented_normalisation_and_nothing_fuzzier() -> None:
    p = _p(text="synthetic   widgets\nare  discussed")
    assert _v(DraftOutput("“synthetic widgets are discussed”"), p).verified  # whitespace only
    assert _v(DraftOutput("“Synthetic widgets are discussed”"), p).dropped  # case matters


def test_a_quote_from_a_non_quotable_licence_is_refused() -> None:
    p = _p(license="All Rights Reserved")
    v = _v(DraftOutput("“synthetic widgets are discussed”"), p)
    assert v.dropped and "license-not-quotable" in v.reasons


def test_a_quote_that_splits_a_grapheme_is_refused() -> None:
    text = "abבְcd"  # beth + sheva (a combining mark)
    p = _p(text=text)
    assert _v(DraftOutput("“ְcd”"), p).dropped  # starts on the mark, not on a letter
    assert _v(DraftOutput("“בְcd”"), p).verified


class _Rejecting:
    def verify(self, citation: Citation) -> CitationResult:
        return CitationResult(ok=False)


def test_an_external_quote_verifier_can_only_reject_more() -> None:
    d = DraftOutput("x", (Citation(ref="Synth 1:1", version_title=VT, quote="widgets"),))
    assert _v(d).verified
    assert "citation-verifier-rejected" in _v(d, verifier=_Rejecting()).reasons


# ---- inside the agent ----------------------------------------------------------------------


def _agent_with(draft: DraftOutput) -> tuple[Env, FakeDraftExplainer]:
    m = FakeDraftExplainer(output=draft)
    return Env(models=ModelSet(explainers=(m,))), m


def test_agent_drops_a_hallucinated_quote_and_keeps_no_trace_of_the_draft_text() -> None:
    env, m = _agent_with(DraftOutput("It says “widgets are strictly forbidden everywhere”."))
    d = env.run()
    (v,) = d.draft_verifications
    assert v.dropped and d.draft_sha256 is None
    assert "forbidden everywhere" not in d.model_dump_json()
    assert any("failed claim verification" in g for g in d.gaps)
    assert d.category is ReleaseCategory.RESEARCH_DOSSIER  # the research itself is unaffected
    assert m.calls == 1


def test_agent_drops_a_fabricated_ref_in_the_draft() -> None:
    env, _ = _agent_with(
        DraftOutput("x", (Citation(ref="Nowhere 1:1", version_title=VT, quote="widgets"),))
    )
    (v,) = env.run().draft_verifications
    assert v.dropped and "cited-ref-not-in-dossier" in v.reasons


def test_agent_keeps_only_the_hash_of_a_verified_draft() -> None:
    draft = DraftOutput("It reads “synthetic widgets are discussed here first”.")
    env, _ = _agent_with(draft)
    d = env.run()
    (v,) = d.draft_verifications
    assert v.verified and d.draft_sha256 == v.draft_sha256
    assert "It reads" not in d.model_dump_json()


def test_a_verified_draft_never_changes_the_release_category() -> None:
    plain = Env().run()
    env, _ = _agent_with(DraftOutput("“synthetic widgets are discussed here first”"))
    assert env.run().category is plain.category
