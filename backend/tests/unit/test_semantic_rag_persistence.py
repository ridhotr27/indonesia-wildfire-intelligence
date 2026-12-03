"""Semantic NASA index keeps citation provenance and rejects incompatible models."""

from pathlib import Path

import pytest
from langchain_core.embeddings import Embeddings

from wildfire_api.rag.models import FetchedDocument, SourceSpec
from wildfire_api.rag.persistence import (
    PersistentIndexError,
    build_persistent_index,
    load_persistent_index,
)


class TinySemanticEmbeddings(Embeddings):
    """Deterministic 384-dimensional stand-in for the Ollama service boundary."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        vector = [0.0] * 384
        vector[0] = float("radiative" in text.casefold() or "frp" in text.casefold())
        vector[1] = float("confidence" in text.casefold())
        vector[2] = 0.1
        return vector


def test_semantic_persistent_index_round_trip_and_citation(tmp_path: Path) -> None:
    source = SourceSpec(
        document_id="nasa-frp-fixture",
        title="NASA FRP definition",
        url="https://www.earthdata.nasa.gov/data/tools/firms",
        media_type="text/html",
        version="fixture-v1",
    )
    document = FetchedDocument(
        source=source,
        final_url=source.url,
        retrieved_at="2026-12-03T00:00:00Z",
        content_hash="a" * 64,
        source_bytes=100,
        text="NASA defines fire radiative power (FRP) as radiative energy emitted by a fire.",
    )
    storage = tmp_path / "semantic-nasa"
    embedding = TinySemanticEmbeddings()
    index, manifest = build_persistent_index(
        [document],
        storage_path=storage,
        approved_sources=[source],
        embeddings=embedding,
        embedding_name="ollama:all-minilm",
        chunking_profile="structure-title-1400-200-v1",
    )
    assert manifest.embedding_dimensions == 384
    assert manifest.embedding_idf is None
    index.close()

    reopened = load_persistent_index(
        storage_path=storage,
        approved_sources=[source],
        embeddings=embedding,
        expected_embedding_name="ollama:all-minilm",
        expected_chunking_profile="structure-title-1400-200-v1",
    )
    try:
        passage = reopened.retrieve("What is FRP?", limit=1)[0]
        assert passage.document_id == source.document_id
        assert str(passage.url) == str(source.url)
        assert passage.content_hash == document.content_hash
        assert passage.version == source.version
        assert passage.untrusted_content is True
    finally:
        reopened.close()

    with pytest.raises(PersistentIndexError, match="incompatible"):
        load_persistent_index(
            storage_path=storage,
            approved_sources=[source],
            embeddings=embedding,
            expected_embedding_name="local-hashing-v1",
        )
