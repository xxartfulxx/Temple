# Audit Samples

Publication run: `20260423-032041`

Canonical generated sample file:

- `/home/debbi/projects/temple/proof/results/20260423-032041/AUDIT_SAMPLES.md`

Representative rows:

| Corpus / Question | Question | Expected | Baseline Answer | Baseline Score | Temple Answer | Temple Score | Why |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `archives_alpha_q01` | What codename did Niva Sorn keep from the archives accord signed at Slate Reach? | `EMBER-81` | `UNKNOWN` | `FAIL` | `EMBER-81` | `PASS` | Baseline returned `UNKNOWN`, which does not exactly match the expected answer. Temple exactly matched after shared normalization. |
| `archives_alpha_q02` | Where was the archives accord signed? | `Slate Reach` | `UNKNOWN` | `FAIL` | `Slate Reach` | `PASS` | Baseline failed exact match. Temple matched the expected location exactly. |
| `archives_alpha_q03` | Who kept the archives accord codename unchanged in the new protocol? | `Niva Sorn` | `Marek Voss` | `FAIL` | `Niva Sorn` | `PASS` | Baseline returned the wrong person. Temple matched the expected person exactly. |
| `archives_alpha_q05` | What herb code appears in both the courier satchel and the flood remedy kit? | `BLUE-ARCHIVES` | `BLUE-ARCHIVES` | `PASS` | `BLUE-ARCHIVES` | `PASS` | Both pipelines matched the expected answer exactly. |
| `archives_alpha_q06` | Who changed Project Ledger Path to Ledger Path Alpha? | `Marek Voss` | `Marek Voss` | `PASS` | `Marek Voss` | `PASS` | Both pipelines matched after the shared parser and normalizer. |
| `archives_alpha_q12` | What room stored the spare relay crystal? | `ROOM-K9` | `ROOM-K9` | `PASS` | `ROOM-K9` | `PASS` | Both pipelines produced the expected short answer exactly. |

Full audit evidence for every question is stored in:

- `/home/debbi/projects/temple/proof/results/20260423-032041/per_question_logs.jsonl`
