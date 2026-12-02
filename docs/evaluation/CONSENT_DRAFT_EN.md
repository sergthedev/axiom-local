# Participant information and consent (English) — DRAFT, NOT FOR USE

> **Draft for owner review (Issue #35).** Do not send, publish or sign. Nobody has been contacted. Text in
> `[OWNER DECISION: ...]` must be decided and filled in by the project owner before any use. Whether data-protection
> law applies, and which, has **not** been assessed; the owner decides whether legal review is needed. A Turkish
> version is in [CONSENT_DRAFT_TR.md](CONSENT_DRAFT_TR.md); the two must say the same thing, and a native speaker must
> review the Turkish text before use.

## 1. What this project is

AXIOM is an open-source, offline data-analysis application. It includes an optional local language model that turns a
written request (for example "show the correlation between two columns") into an analysis plan that the user must
confirm before anything is computed. To find out how well such a system understands real requests, the project needs
requests written by people, not by the system's developers or by an AI tool.

Project owner and contact: `[OWNER DECISION: name or role, and a contact channel]`.

## 2. What you are asked to do

`[OWNER DECISION: keep the role(s) that apply to this invitation]`

- **Author:** write short analysis requests in Turkish, English or both, against table layouts (column names only)
  that we show you. Proposed amount for the pilot: about 30 requests in one or two sessions, estimated at
  `[OWNER DECISION: hours, to be replaced by measured pilot times]`. Follow [the author instructions](AUTHOR_INSTRUCTIONS.md).
- **Reviewer (annotator):** for each request, independently record which answers would be acceptable (a specific
  analysis, a clarifying question, or a refusal). You do not see any system output.
- **Adjudicator or expert reviewer:** resolve disagreements between reviewers, or review Turkish wording or
  statistical content.

Taking part is voluntary. You may stop at any time without giving a reason.

## 3. What is collected, and what is not

Collected:

- the text you write or the labels you give;
- a pseudonymous code (for example `A-07`) linking your contributions to each other;
- optionally, one role label from a fixed list (student, analyst, researcher, other);
- the time you spent, if you agree to it being recorded `[OWNER DECISION: record time yes/no]`.

Not collected in the data: your name, contact details, employer, or any personal information. The link between your
code and your identity (needed for compensation, attribution or withdrawal) is kept by the owner only, separately from
the data and outside the public repository `[OWNER DECISION: where, and for how long]`.

Please do **not** put real personal data, real names, confidential company information or real records in any request.

## 4. How your contribution is used

- To evaluate AXIOM's request understanding. Your requests are divided into three groups: a development group (used to
  build and improve the system), a validation group (used to choose between designs) and a test group (kept sealed and
  used only for a pre-registered final measurement).
- Training use: `[OWNER DECISION: may development-group requests be used to train or fine-tune a model? yes/no]`.
  Test-group and validation-group requests are never used for training.
- Publication: `[OWNER DECISION: e.g. development requests published under CC BY 4.0 (proposal from the protocol);
  test requests not published until their final use, then published or kept private]`.
- Attribution: `[OWNER DECISION: listed by name if you wish / not listed / your choice]`.
- Your contributions are not used to evaluate *you*.

## 5. Compensation

`[OWNER DECISION: amount and form, or a clear statement that there is none]`. This draft does not assume unpaid work.

## 6. Withdrawal

You may withdraw at any time before the freeze date `[OWNER DECISION: date or event]`, and all your contributions will
be deleted. After the freeze, the sets are fixed and their fingerprints (hashes) are published, so removing items
would change a recorded measurement. After that date: `[OWNER DECISION: e.g. contributions are removed from every
future release and publication, and the change is recorded, but past results computed on them are not recomputed]`.

## 7. Confidentiality you are asked to keep

To keep the test fair, please:

- do not use ChatGPT, Claude or any other AI tool to write, translate or rephrase your requests;
- do not share your requests or labels with other participants or publish them;
- do not look at AXIOM's source code, rules or training data while you take part.

## 8. Risks and benefits

Risks are expected to be small: the time spent, and the possibility that a request you wrote becomes public under the
licence above. There is no direct benefit beyond `[OWNER DECISION: compensation / attribution]`.

## 9. Questions and complaints

`[OWNER DECISION: contact channel; whether an independent contact exists]`.

## 10. Consent

Please tick each statement you agree with. Leaving any box unticked means you will not take part.

- [ ] I have read this information and had the chance to ask questions.
- [ ] I agree to take part as: `[role]`.
- [ ] I agree that my contributions are used as described in section 4, under the licence `[licence]`.
- [ ] I understand that I can withdraw as described in section 6.
- [ ] I will not include real personal or confidential data in my requests.
- [ ] I will not use AI tools to write or rephrase my requests.

Pseudonymous code (filled in by the owner): `______`   Date: `______`

The signed or ticked form is kept by the owner, outside the repository. Only the consent record identifier and its
date appear in the dataset card.
