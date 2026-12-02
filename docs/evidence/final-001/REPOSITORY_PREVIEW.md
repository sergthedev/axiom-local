# Repository presentation cleanup

2026-12-02. The owner requested a cleaner product-facing branch and separation of tool-specific development instructions. This documentation-only candidate descends from the emergency recovery checkpoint `6bfe797e76e388434555264866cf009d8e697a06` (PR #49).

- Updated public overview, capability/status table, model card, citation, security policy, desktop overview, roadmap and evidence navigation to distinguish actual implementation, prior measurements, candidate status and unfinished work.
- Removed only the tool-specific `CLAUDE.md` and two `.claude/skills/` files from the preview tree. The original working checkpoint retains them byte-for-byte; use that branch for engineering. The generic contribution and scientific-integrity rules remain.
- Preserved source code, lockfiles, workflows, tests, licenses, references, historical experiments and the contribution ledger. Historical authorship and commit messages remain unchanged. No claim of exclusively human-authored work.
- The repository is public: the working branch is not private and removing a path from this tree does not erase it from Git history.
- Original checkpoint CI: Core macOS job 143311106647, Windows job 143311107027 and Studio job 143311106625 succeeded. No fresh local tests were executed for this documentation change. No native QA or staged build is claimed; the emergency stop remains in force.
