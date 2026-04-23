# Scoring Rules

These rules apply identically to both `baseline` and `temple`.

## Parsing

The model output is parsed by taking the first non-empty line.

Exact code used:

```python
def parse_answer(raw_output: str) -> str:
    if not raw_output:
        return ""
    for line in raw_output.splitlines():
        candidate = line.strip()
        if candidate:
            return candidate
    return ""
```

Implications:

- blank output becomes `""`
- multi-line output uses only the first non-empty line
- no manual cleanup happens after this parser

## Normalization

The parsed answer is normalized by trimming outer whitespace and stripping surrounding quote characters.

Exact code used:

```python
def normalize_answer(value: str) -> str:
    return value.strip().strip('"').strip("'")
```

Implications:

- ` ROOM-K9 ` becomes `ROOM-K9`
- `"ROOM-K9"` becomes `ROOM-K9`
- `'ROOM-K9'` becomes `ROOM-K9`

No other normalization is applied.

- case is not changed
- punctuation is not rewritten
- words are not reordered
- spelling is not corrected

## Exact Match

The exact score is identical for both pipelines.

Exact code used:

```python
def exact_match(predicted: str, expected: str) -> bool:
    return normalize_answer(predicted) == normalize_answer(expected)
```

## How `UNKNOWN` Is Scored

- If the normalized model output is `UNKNOWN` and the expected answer is something else, the answer is scored `FAIL`.
- If the expected answer were literally `UNKNOWN`, it would score `PASS` only by exact normalized match.

## How Malformed Outputs Are Scored

Malformed output is not manually repaired.

Examples:

- empty output: `FAIL`
- explanatory sentence instead of the short answer: usually `FAIL`
- JSON output: usually `FAIL`
- extra prefix/suffix text: usually `FAIL`
- correct answer wrapped in quotes: can still `PASS` because quotes are stripped by the shared normalizer

## Score Reasons

The benchmark also records a short explanation of why the answer passed or failed.

Typical reasons include:

- normalized output exactly matched normalized expected answer
- normalized output differed from normalized expected answer
- model returned UNKNOWN and expected answer was different
- model returned empty output

## Citation Hit

The benchmark separately records whether retrieved document ids intersect the question's evidence ids.

That citation-hit field is logged for both pipelines, but exact-answer scoring remains the primary correctness measure used in the summary.

## Shared Scoring Guarantee

Both pipelines use the same:

- parser
- normalization rule
- exact-match rule
- failure handling
- retry limit

There is no manual correction, no answer editing, and no post-hoc cleanup after generation.
