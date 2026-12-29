"""Persist intentions in save order, independently of any production run."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from sqlite3 import Connection, Error
from typing import Optional

from bible_music.app.production_objectives.errors import ObjectiveStorageError
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.generation_request import GeneratorIdentity
from bible_music.domain.production_objective import ProductionObjective
from bible_music.domain.scripture import SongPassage

from ._song_passage import SONG_PASSAGE_FILTER, song_passage_key
from .arrangements import latest_approval
from .sqlite import write_transaction


class SqliteProductionObjectives:
    def __init__(
        self, connect: Callable[[], AbstractContextManager[Connection]]
    ) -> None:
        self._connect = connect

    def save_objective(self, objective: ProductionObjective) -> None:
        generator = objective.generator
        try:
            with self._connect() as connection, write_transaction(connection):
                if latest_approval(connection, objective.song) != objective.approval:
                    raise ValueError(
                        "Reopen the latest approval for this song before saving."
                    )
                connection.execute(
                    """
                    INSERT INTO production_objectives (
                        objective_id, arrangement_id, revision, provider, engine, model,
                        performances, automatic_review
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                    (
                        objective.objective_id,
                        objective.approval.arrangement_id,
                        objective.approval.revision,
                        generator.provider,
                        generator.engine,
                        generator.model,
                        objective.performances,
                        objective.automatic_review,
                    ),
                )
        except (Error, OverflowError) as error:
            raise ObjectiveStorageError(
                "Could not save the production objective."
            ) from error

    def latest_objective(self, song: SongPassage) -> Optional[ProductionObjective]:
        try:
            with self._connect() as connection:
                row = connection.execute(
                    f"""
                    SELECT objective.* FROM production_objectives AS objective
                    JOIN arrangement_revisions USING (arrangement_id, revision)
                    WHERE {SONG_PASSAGE_FILTER} ORDER BY objective.position DESC LIMIT 1
                """,
                    song_passage_key(song),
                ).fetchone()
                if row is None:
                    return None
                return ProductionObjective.reconstitute(
                    row["objective_id"],
                    song,
                    ArrangementRevision(row["arrangement_id"], row["revision"]),
                    GeneratorIdentity(row["provider"], row["engine"], row["model"]),
                    row["performances"],
                    bool(row["automatic_review"]),
                )
        except (Error, ValueError, TypeError) as error:
            raise ObjectiveStorageError(
                "Could not read the production objective."
            ) from error
