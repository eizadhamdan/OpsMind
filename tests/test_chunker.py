from modules.knowledge.ingestion.chunker import chunk_text


def test_chunks_respect_max_and_cover_text():
    text = "\n\n".join(f"Paragraph {i}. " + "word " * 60 for i in range(10))
    chunks = chunk_text(text, max_chars=400, overlap=50)
    assert chunks and all(len(c) <= 460 for c in chunks)
    assert "Paragraph 0." in chunks[0] and "Paragraph 9." in chunks[-1]


def test_empty_text():
    assert chunk_text("") == []
