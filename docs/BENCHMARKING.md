# Benchmarking

`benchmarks/retrieval_benchmark.py` provides a deterministic evaluation harness with recall and precision measurements over labeled cases. Add the same cases to full-history, sliding-window, summarization, keyword, and embedding retrieval strategies to compare them using identical queries.

The repository does not claim superiority without measured provider-backed results. Production benchmark runs should record model, corpus, embedding model, K, latency, token usage, answer accuracy, source attribution, and cost.
