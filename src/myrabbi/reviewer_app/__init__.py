"""Local, authenticated, browser-based reviewer application (Phase 3, section 10).

This is a REVIEW TOOL, not a source of rulings. Design invariants (see docs/REVIEWER_APP.md):

* A decision is recorded ONLY with an Ed25519 signature made by the signed-in reviewer's OWN
  key, which is unlocked from the reviewer's encrypted key file with their passphrase for each
  signing action. No model, admin session or the application itself can sign for a reviewer.
* Every write goes through the existing :class:`~myrabbi.review.workspace.ReviewWorkspace` and
  :class:`~myrabbi.reviewed.library.ReviewedAnswerLibrary` (versioning, append-only history,
  revocation, topic authorisation, ``production`` refusal of synthetic keys are unchanged).
* The server binds to loopback only. Source text is untrusted data and is always escaped.
* Nothing produced here is released to users; packages are UNAPPROVED until a real, enrolled
  reviewer signs.
"""

from myrabbi.reviewer_app.config import AppConfig
from myrabbi.reviewer_app.security import NonLoopbackError, require_loopback

__all__ = ["AppConfig", "NonLoopbackError", "require_loopback"]
