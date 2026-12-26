# ADR-006: Two visual retrieval paths
No local GPU → (1) page images embedded with multimodal `gemini-embedding-2` (cross-modal text→image search) and Gemini
vision captions/OCR; (2) ColPali on a Colab GPU via a tunnelled HTTP endpoint (optional), or locally with a GPU.
Both are compared with text retrievers in the retrieval benchmark.
