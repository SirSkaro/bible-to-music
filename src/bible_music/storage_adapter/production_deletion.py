"""Preview and remove selected production data from a workspace."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from json import dumps
from sqlite3 import Connection, Error

from bible_music.app.passage_planning.errors import (
    PassagePlanNotFound,
    PassageStorageError,
)
from bible_music.app.take_review.errors import (
    TakeReviewInputNotFound,
    TakeReviewStorageError,
)
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.production_deletion import DeletionImpact
from bible_music.domain.scripture import PassagePlanRevision
from bible_music.domain.take import AudioRevisionRef

from .sqlite import write_transaction


class SqliteProductionDeletion:
    def __init__(
        self, connect: Callable[[], AbstractContextManager[Connection]]
    ) -> None:
        self._connect = connect

    def preview_take_deletion(self, take_id: str) -> DeletionImpact:
        try:
            with self._connect() as connection:
                return _read_take_deletion_impact(connection, take_id)
        except Error as error:
            raise TakeReviewStorageError("Could not preview deletion.") from error

    def delete_take(self, take_id: str) -> DeletionImpact:
        try:
            with self._connect() as connection, write_transaction(connection):
                impact = _read_take_deletion_impact(connection, take_id)
                _remove_production_data(connection, impact)
                return impact
        except Error as error:
            raise TakeReviewStorageError("Could not delete production data.") from error

    def preview_passage_plan_deletion(
        self, plan_revision: PassagePlanRevision
    ) -> DeletionImpact:
        try:
            with self._connect() as connection:
                return _read_passage_plan_deletion_impact(connection, plan_revision)
        except Error as error:
            raise PassageStorageError("Could not preview deletion.") from error

    def delete_passage_plan(self, plan_revision: PassagePlanRevision) -> DeletionImpact:
        try:
            with self._connect() as connection, write_transaction(connection):
                impact = _read_passage_plan_deletion_impact(connection, plan_revision)
                _remove_production_data(connection, impact)
                connection.execute(
                    "DELETE FROM passage_plans WHERE plan_id = ? AND plan_revision = ?",
                    (plan_revision.plan_id, plan_revision.revision),
                )
                return impact
        except Error as error:
            raise PassageStorageError("Could not delete production data.") from error


def _read_take_deletion_impact(connection: Connection, take_id: str) -> DeletionImpact:
    removed, retained = _take_arrangements(connection, take_id)
    return _read_deletion_impact(
        connection,
        take_ids=(take_id,),
        removed_arrangements=removed,
        retained_arrangements=retained,
    )


def _read_passage_plan_deletion_impact(
    connection: Connection, plan_revision: PassagePlanRevision
) -> DeletionImpact:
    take_ids, arrangements = _passage_plan_contents(connection, plan_revision)
    return _read_deletion_impact(
        connection,
        take_ids=take_ids,
        removed_arrangements=arrangements,
        retained_arrangements=(),
    )


def _read_deletion_impact(
    connection: Connection,
    *,
    take_ids: tuple[str, ...],
    removed_arrangements: tuple[ArrangementRevision, ...],
    retained_arrangements: tuple[ArrangementRevision, ...],
) -> DeletionImpact:
    take_keys = dumps(take_ids)
    audio = connection.execute(
        """
        SELECT take_id, revision, length(payload) FROM take_audio_revisions
        WHERE take_id IN (SELECT value FROM json_each(?)) ORDER BY take_id, revision
        """,
        (take_keys,),
    ).fetchall()
    blind_reviews = connection.execute(
        """
        SELECT review_id FROM take_reviews
        WHERE take_id IN (SELECT value FROM json_each(?))
           OR (arrangement_id, arrangement_revision) IN (
                SELECT value ->> 0, value ->> 1 FROM json_each(?)
           )
        ORDER BY review_id
        """,
        (take_keys, dumps(_arrangement_keys(removed_arrangements))),
    )
    rubric_ids = tuple(
        review_id
        for (review_id,) in connection.execute(
            """
            SELECT review_id FROM rubric_reviews
            WHERE take_id IN (SELECT value FROM json_each(?)) ORDER BY review_id
            """,
            (take_keys,),
        )
    )
    lists = connection.execute(
        """
        SELECT DISTINCT list_id FROM saved_finalists
        WHERE review_id IN (SELECT value FROM json_each(?)) ORDER BY list_id
        """,
        (dumps(rubric_ids),),
    )
    return DeletionImpact(
        take_ids=take_ids,
        audio_revisions=tuple(
            AudioRevisionRef(take_id, revision) for take_id, revision, _ in audio
        ),
        removed_arrangements=removed_arrangements,
        retained_arrangements=retained_arrangements,
        blind_review_ids=tuple(review_id for (review_id,) in blind_reviews),
        rubric_review_ids=rubric_ids,
        finalist_list_ids=tuple(list_id for (list_id,) in lists),
        encoded_recording_bytes_to_remove=sum(size for _, _, size in audio),
    )


def _passage_plan_contents(
    connection: Connection, plan: PassagePlanRevision
) -> tuple[tuple[str, ...], tuple[ArrangementRevision, ...]]:
    key = (plan.plan_id, plan.revision)
    if (
        connection.execute(
            "SELECT 1 FROM passage_plans WHERE plan_id = ? AND plan_revision = ?", key
        ).fetchone()
        is None
    ):
        raise PassagePlanNotFound("The selected passage plan is unavailable.")
    takes = connection.execute(
        """
        SELECT take_id FROM registered_takes AS take
        JOIN arrangement_revisions AS arrangement
          ON arrangement.arrangement_id = take.arrangement_id
         AND arrangement.revision = take.arrangement_revision
        WHERE arrangement.plan_id = ? AND arrangement.plan_revision = ? ORDER BY take_id
        """,
        key,
    )
    arrangements = connection.execute(
        """
        SELECT arrangement_id, revision FROM arrangement_revisions
        WHERE plan_id = ? AND plan_revision = ? ORDER BY arrangement_id, revision
        """,
        key,
    )
    return (
        tuple(take_id for (take_id,) in takes),
        tuple(
            ArrangementRevision(arrangement_id, revision)
            for arrangement_id, revision in arrangements
        ),
    )


def _take_arrangements(
    connection: Connection, take_id: str
) -> tuple[tuple[ArrangementRevision, ...], tuple[ArrangementRevision, ...]]:
    row = connection.execute(
        """
        SELECT arrangement_id, arrangement_revision FROM registered_takes WHERE take_id = ?
        """,
        (take_id,),
    ).fetchone()
    if row is None:
        raise TakeReviewInputNotFound(f"Take {take_id!r} is unavailable.")
    arrangement_id, revision = row
    arrangement = ArrangementRevision(arrangement_id, revision)
    shared = connection.execute(
        """
        SELECT 1 FROM registered_takes
        WHERE arrangement_id = ? AND arrangement_revision = ? AND take_id <> ? LIMIT 1
        """,
        (arrangement_id, revision, take_id),
    ).fetchone()
    if shared is not None:
        return (), (arrangement,)
    return (arrangement,), ()


def _arrangement_keys(
    arrangements: tuple[ArrangementRevision, ...],
) -> tuple[tuple[str, str], ...]:
    return tuple((item.arrangement_id, item.revision) for item in arrangements)


def _remove_production_data(connection: Connection, impact: DeletionImpact) -> None:
    _delete_rows(
        connection,
        "list_id",
        impact.finalist_list_ids,
        (
            "saved_finalists",
            "saved_finalist_lists",
        ),
    )
    _delete_rows(connection, "review_id", impact.rubric_review_ids, ("rubric_reviews",))
    _delete_rows(
        connection,
        "review_id",
        impact.blind_review_ids,
        (
            "take_review_finding_observed_words",
            "take_review_finding_words",
            "take_review_findings",
            "take_review_words",
            "take_reviews",
        ),
    )
    _delete_rows(
        connection,
        "take_id",
        impact.take_ids,
        (
            "take_audio_repairs",
            "take_audio_revisions",
            "registered_takes",
        ),
    )
    keys = _arrangement_keys(impact.removed_arrangements)
    connection.executemany(
        "DELETE FROM arrangement_placements WHERE arrangement_id = ? AND arrangement_revision = ?",
        keys,
    )
    connection.executemany(
        "DELETE FROM arrangement_revisions WHERE arrangement_id = ? AND revision = ?",
        keys,
    )


def _delete_rows(
    connection: Connection,
    key: str,
    identities: tuple[str, ...],
    tables: tuple[str, ...],
) -> None:
    parameters = (dumps(identities),)
    for table in tables:
        connection.execute(
            f"DELETE FROM {table} WHERE {key} IN (SELECT value FROM json_each(?))",
            parameters,
        )
