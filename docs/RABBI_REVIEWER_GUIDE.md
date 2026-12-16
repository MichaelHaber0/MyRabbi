# MyRabbi — Guide for a Reviewing Rabbi

**Status: DRAFT for a real reviewer. No rabbi has reviewed anything yet. Nothing in this repository is
rabbinically approved** (see BLOCKERS B-021). Everything described here is software you run on your
own computer.

## What MyRabbi is, and what we are asking

MyRabbi is a research and learning assistant that shows people **sources**. It is not a posek and it
does not issue rulings. For a practical question ("is it permitted to…"), the system answers **only**
with text a rabbi has personally written and signed. If no signed answer applies to that person's
community and circumstances, it says so and suggests asking their own rabbi.

We are asking you to do one thing: **decide, in your own words, what MyRabbi may say for a defined
question and a defined community.** You are never asked to approve something a computer wrote.

## You are in control

* **Nothing is approved unless you sign it** with a private key only you hold.
* You may **reject** any question, ask for **more research**, or **revoke** something you signed before.
  You never need to give a reason beyond a short note.
* You decide which communities, traditions, authorities, circumstances and exceptions an answer covers.
  If the matter is genuinely disputed, you may decline to give a single answer.
* A computer can never sign for you. A reviewer key that is lost or stolen can be revoked immediately,
  and every answer it signed stops being sent.
* Your decisions are recorded locally in a signed log. We cannot alter your wording.

## One-time setup (about 10 minutes, with help from the operator)

1. **Create your signing key.** On your own computer:

   ```bash
   uv run python scripts/reviewer_cli.py keygen --id human/<your-name> --out my-key.pem --topics shabbat,kashrut
   ```

   Choose a passphrase of at least 12 characters. The tool writes your **private key** (encrypted with the
   passphrase) to `my-key.pem`. **Keep this file private. Never email it or upload it.**

2. The tool then prints a short block labelled "enrolment entry". It contains only your **public** key,
   your name and the topics you cover. Send **only that block** to the operator. (A public key cannot
   sign anything; it only lets the system recognise your signature.)

3. The operator adds your entry to `reviewers.json`. Only the operator can do this; no message or
   program can enrol a reviewer.

## Everyday use

All commands start with `uv run python scripts/reviewer_cli.py`.

| I want to… | Command |
|---|---|
| See what is waiting for me | `queue` |
| Read a question and the suggested sources | `show <candidate-id>` |
| Read the exact stored text of a source | `source "<reference>"` |
| Start writing an answer | `template <candidate-id> > answer.json` |
| Sign and publish my answer | `approve <candidate-id> --answer answer.json --key my-key.pem` |
| Decline a question | `reject <candidate-id> --reason "…" --key my-key.pem --id human/<your-name>` |
| Ask for more research first | `research <candidate-id> --reason "…" --key my-key.pem --id human/<your-name>` |
| Withdraw something I signed | `revoke <answer-id> --reason "…" --key my-key.pem --id human/<your-name>` |
| Record that I disagree with another reviewer's answer | `dissent <answer-id> --version N --dissent-id d1 --note "…" --key … --id …` |
| Close a dissent (someone other than the dissenter) | `resolve <dissent-id> --outcome "…" --key … --id …` |

### What the candidates are

The `data/review/candidates/` folder holds neutral **questions** for prayer, blessings, Shabbat,
holidays, kashrut and everyday practice. Each lists *suggested* sources found by a search tool.
**The suggestions may be irrelevant or wrong; you choose, or replace, the sources.** No candidate
contains an answer. Please feel free to reject any question as badly framed.

`data/review/CANDIDATE_INDEX.md` lists every candidate by priority tier (P1 first), and
`data/review/candidate_meta.json` holds, for each, the missing circumstances, the areas of possible
difference (as questions), unranked names of works to consult and a checklist. The tiers and these
notes are an engineer's opinion and UNVERIFIED; ignore any of them you disagree with.

### Writing an answer (`answer.json`)

The `template` command produces a file with these parts:

* `answer_text` — **your** words. Sent to users exactly as written.
* `question_variants` — the exact phrasings your answer covers. Matching is exact, never "similar".
* `scope` — the community, tradition, authorities, required/excluded customs and circumstances, and any
  exceptions. **A tradition label alone never makes an answer apply**; if you leave a field empty it
  means "not restricted on this point", so please be deliberate.
* `evidence` — for each source: the reference, the edition title and an **exact quote**. The tool refuses
  quotes that are not word-for-word in the stored text, so we never misquote.
* `reviewer_id` — your id, `human/<your-name>`.

Then run `approve`. You will be asked for your passphrase. The tool checks everything, signs it, and
records the decision.

### Comparing editions

`source "<reference>"` prints every stored edition at that place and tells you whether they agree after
normalising spelling and punctuation. If editions differ, choose the one you rely on in `evidence`.
**We have not verified every edition's licence or accuracy**; the licence label shown is what the data
provider claims.

## What you are *not* being asked

* To rank rabbinic authorities, or to approve any ranking. (Authority policy is a separate, opt-in
  reviewing task.)
* To endorse the product, a model, or the whole library.
* To review anything at speed. If you are unsure, `reject` or `research` is always a valid answer.

## Privacy

No user messages are ever shown to you in this process. Candidates are generic questions written by
the engineers, not users' questions.

## Questions or problems

Contact the founder (Michael Haber). If you think your key has been exposed, tell the operator
immediately so that it can be revoked.
