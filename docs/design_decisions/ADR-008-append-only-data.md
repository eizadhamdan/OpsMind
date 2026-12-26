# ADR-008: Append-only data batches
Synthetic and public data are added in named batches; keys and versions continue; documents are content-addressed so
re-runs skip unchanged files and create new versions for changed ones. Benchmarks can therefore be re-run as data grows.
