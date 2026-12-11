# Memory Strategy Comparison

This offline evaluation uses synthetic fixtures and makes no provider requests. UTF-8 bytes are reported as a text-size upper bound, not as model tokens.

## Short-term context

| Strategy | Messages | Serialized bytes upper bound | Old fact retained | Latest question retained |
|---|---:|---:|---|---|
| current six-message recency window | 6 | 731 | False | True |
| explicit-fact summary plus recent messages under allocated history budget | 5 | 654 | True | True |

The budgeted alternative reserves space for system text, tool schemas, current user text, memory, and output before allocating history. It keeps a narrow explicit-fact summary and then the newest complete messages. Provider-reported token comparisons remain pending; current application behavior was not changed.

## Long-term retrieval

| Strategy | Queries correct | Accuracy | Rows returned |
|---|---:|---:|---:|
| Current all-active-memory context | 4/5 | 80% | 20 |
| Keyword-ranked top 1 | 4/5 | 80% | 3 |

The alternative returned fewer unrelated memory rows on this small synthetic query set. It is not a semantic retriever and needs a broader privacy and quality evaluation before production use. The existing fresh-process update/forget evidence remains in [MEMORY_EVALUATION.json](MEMORY_EVALUATION.json).
