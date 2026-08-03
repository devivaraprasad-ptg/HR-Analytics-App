// Phase 4a — Neo4j native vector index on PerformanceReview embeddings.
// Dimensions must match BEDROCK_EMBEDDING_DIMENSIONS (default 1024 for Titan V2).
//
// Apply after embeddings are written (or before — Neo4j 5.x allows empty index):
//   cypher-shell -f phase4a/index.cypher
//   python -m phase4a.create_index

CREATE VECTOR INDEX performance_review_embedding IF NOT EXISTS
FOR (n:PerformanceReview)
ON (n.embedding)
OPTIONS {
  indexConfig: {
    `vector.dimensions`: 1024,
    `vector.similarity_function`: 'cosine'
  }
};
