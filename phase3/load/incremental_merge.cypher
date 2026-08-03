// Templated MERGE statements for incremental updates after initial bulk import.
// Use only for small delta loads — full refresh should re-run export + neo4j-admin import.

// Example: upsert a single Employee node
// MERGE (e:Employee {employment_id: $employment_id})
// SET e += $props;
