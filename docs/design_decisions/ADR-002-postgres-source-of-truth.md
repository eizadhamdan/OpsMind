# ADR-002: PostgreSQL is the source of truth
Vector indexes (Qdrant) and the graph (Neo4j) are derived and rebuildable. Consequence: reindexing after changing
`EMBEDDING_DIM` or the embedding model is a command, not a migration project.
