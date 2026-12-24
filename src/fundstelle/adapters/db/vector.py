"""Embeddings in PostgreSQL and exact search over them (FR-SU-03, ADR-0012)."""

from collections.abc import Mapping

from sqlalchemy import Engine, and_, delete, insert, select

from fundstelle.adapters.db.lexical import ranked_hits
from fundstelle.adapters.db.models import DocumentRow, EmbeddingRow, SectionRow
from fundstelle.domain.models import RankedHit


class SqlEmbeddingRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def missing(self, model_name: str) -> dict[str, str]:
        statement = (
            select(SectionRow.section_id, SectionRow.search_text)
            .outerjoin(
                EmbeddingRow,
                and_(
                    EmbeddingRow.section_id == SectionRow.section_id,
                    EmbeddingRow.model_name == model_name,
                ),
            )
            .where(EmbeddingRow.section_id.is_(None))
            .order_by(SectionRow.document_id, SectionRow.position)
        )
        with self._engine.connect() as connection:
            return {section_id: text for section_id, text in connection.execute(statement)}

    def save(self, model_name: str, vectors: Mapping[str, list[float]]) -> None:
        if not vectors:
            return
        rows = [
            {
                "section_id": section_id,
                "model_name": model_name,
                "dimension": len(vector),
                "embedding": vector,
            }
            for section_id, vector in vectors.items()
        ]
        with self._engine.begin() as connection:
            connection.execute(insert(EmbeddingRow), rows)

    def delete(self, model_name: str) -> None:
        with self._engine.begin() as connection:
            connection.execute(delete(EmbeddingRow).where(EmbeddingRow.model_name == model_name))


class SqlVectorSearch:
    def __init__(self, engine: Engine, model_name: str) -> None:
        self._engine = engine
        self._model_name = model_name

    def search(self, vector: list[float], k: int) -> list[RankedHit]:
        distance = EmbeddingRow.embedding.cosine_distance(vector)
        statement = (
            select(SectionRow.section_id, SectionRow.position, 1 - distance)
            .join(EmbeddingRow, EmbeddingRow.section_id == SectionRow.section_id)
            .join(DocumentRow, DocumentRow.id == SectionRow.document_id)
            .where(DocumentRow.is_active, EmbeddingRow.model_name == self._model_name)
            .order_by(distance, DocumentRow.doc_key, SectionRow.position)
            .limit(k)
        )
        with self._engine.connect() as connection:
            return ranked_hits(connection, statement)
