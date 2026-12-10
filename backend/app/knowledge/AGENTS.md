# AGENTS.md — backend/app/knowledge

The code map of `app/knowledge/`. [backend/AGENTS.md](../../AGENTS.md) holds the backend's commands and rules, and this file never repeats them.

## Code map

- `chunking.py`: `chunk_library()`, the advice and the help in `help/`, each chunk with its `kind`: a chunk per section, under the path of its `#`, `##` and `###` headings, and a section longer than the setting's size split between its paragraphs. Raise `CHUNKER_REVISION` when the same library would give other chunks, so that the ingestion replaces them all.
- `store.py`: `KnowledgeStore`, the chunks with their text in the FTS5 table `knowledge_chunks_fts`, under Porter stemming, which `add()` and `delete()` write in one transaction ([ADR-0033](../../../docs/adr/0033-one-image-with-sqlite.md)). `full_text_query()` quotes each word, so that nothing in a question is query syntax, and drops the `STOP_WORDS`, because FTS5 drops none.
- `ingest.py`: the command. `chunk_id()` derives from the model, the chunker version, the path and the content, so a changed chunk gets a new ID.
- `search.py`: `search_knowledge()` and `search_by_vector()`, within one kind or both, fuse the vector and full-text rankings with `fuse()`, Reciprocal Rank Fusion.
