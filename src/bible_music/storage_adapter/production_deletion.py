"""Preview and remove selected production data from a workspace."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from json import dumps
from sqlite3 import Connection, Error

from bible_music.app.deletion_impact import plan_deletion_confirmation
from bible_music.app.passage_planning.errors import (
    OutstandingGeneration,
    PassagePlanNotFound,
    PassageStorageError,
)
from bible_music.app.take_review.errors import (
    TakeReviewInputNotFound,
    TakeReviewStorageError,
)
from bible_music.domain.arrangement import ArrangementRevision
from bible_music.domain.finalist_list import FinalistList
from bible_music.domain.production_deletion import (
    DeletionImpact,
    SongPassageCleanupImpact,
    SongPassageRetention,
)
from bible_music.domain.scripture import PassagePlanRevision, SongPassage
from bible_music.domain.take import AudioRevisionRef

from .finalists import read_keeper_selection, write_keeper_selection
from .production_runs import OUTSTANDING_GENERATION
from .sqlite import write_transaction
from .takes import read_song_passage_take_ids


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

    def delete_passage_plan(
        self, plan_revision: PassagePlanRevision, confirmation: str
    ) -> DeletionImpact:
        try:
            with self._connect() as connection, write_transaction(connection):
                impact = _read_passage_plan_deletion_impact(connection, plan_revision)
                if plan_deletion_confirmation(plan_revision, impact) != confirmation:
                    raise PassageStorageError(
                        "The affected records changed. Review the updated deletion preview before confirming."
                    )
                _remove_production_data(connection, impact)
                connection.execute(
                    "DELETE FROM passage_plans WHERE plan_id = ? AND plan_revision = ?",
                    (plan_revision.plan_id, plan_revision.revision),
                )
                return impact
        except Error as error:
            raise PassageStorageError("Could not delete production data.") from error

    def preview_song_passage_cleanup(
        self, song_passage: SongPassage, retention: SongPassageRetention
    ) -> SongPassageCleanupImpact:
        try:
            with self._connect() as connection:
                return _read_song_passage_cleanup(connection, song_passage, retention)
        except Error as error:
            raise TakeReviewStorageError(
                "Could not preview song passage cleanup."
            ) from error

    def clean_up_song_passage(
        self,
        song_passage: SongPassage,
        retention: SongPassageRetention,
        expected_shortlist_id: str,
    ) -> DeletionImpact:
        try:
            with self._connect() as connection, write_transaction(connection):
                cleanup = _read_song_passage_cleanup(
                    connection, song_passage, retention
                )
                if cleanup.saved_selection.shortlist.list_id != expected_shortlist_id:
                    raise TakeReviewInputNotFound(
                        "The saved keeper selection changed. Preview cleanup again."
                    )
                if cleanup.replaces_saved_shortlist:
                    write_keeper_selection(
                        connection,
                        FinalistList.create_keeper_only_selection(
                            cleanup.saved_selection
                        ),
                    )
                _remove_production_data(connection, cleanup.deletion)
                return cleanup.deletion
        except Error as error:
            raise TakeReviewStorageError(
                "Could not clean up the song passage."
            ) from error


def _read_take_deletion_impact(connection: Connection, take_id: str) -> DeletionImpact:
    if (
        connection.execute(
            "SELECT 1 FROM registered_takes WHERE take_id = ?", (take_id,)
        ).fetchone()
        is None
    ):
        raise TakeReviewInputNotFound(f"Take {take_id!r} is unavailable.")
    return _read_takes_deletion_impact(connection, (take_id,))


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


def _read_song_passage_cleanup(
    connection: Connection, song_passage: SongPassage, retention: SongPassageRetention
) -> SongPassageCleanupImpact:
    saved = read_keeper_selection(connection, song_passage)
    if saved is None:
        raise TakeReviewInputNotFound(
            "Choose a keeper for this song passage before cleanup."
        )
    retained = retention.retained_take_ids(saved)
    take_ids = tuple(
        take_id
        for take_id in read_song_passage_take_ids(connection, song_passage)
        if take_id not in retained
    )
    return SongPassageCleanupImpact(
        saved, retained, _read_takes_deletion_impact(connection, take_ids)
    )


def _read_takes_deletion_impact(
    connection: Connection, take_ids: tuple[str, ...]
) -> DeletionImpact:
    removed, retained = _classify_affected_arrangements(connection, take_ids)
    return _read_deletion_impact(
        connection,
        take_ids=take_ids,
        removed_arrangements=removed,
        retained_arrangements=retained,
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
    removed = dumps(_arrangement_keys(removed_arrangements))
    objectives = connection.execute(
        """
        SELECT objective_id FROM production_objectives
        WHERE (arrangement_id, revision) IN (
            SELECT value ->> 0, value ->> 1 FROM json_each(?)
        ) ORDER BY position
        """,
        (removed,),
    )
    blind_reviews = connection.execute(
        """
        SELECT review_id FROM take_reviews
        WHERE take_id IN (SELECT value FROM json_each(?))
           OR (arrangement_id, arrangement_revision) IN (
                SELECT value ->> 0, value ->> 1 FROM json_each(?)
           )
        ORDER BY review_id
        """,
        (take_keys, removed),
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
        objective_ids=tuple(identity for (identity,) in objectives),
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
    pending = connection.execute(
        f"""SELECT op.source_start FROM plan_runs AS r JOIN paid_operations AS op USING (run_id)
           LEFT JOIN generation_requests AS request USING (run_id, operation_id)
           WHERE r.plan_id = ? AND r.plan_revision = ? AND op.kind = 'generation'
             AND {OUTSTANDING_GENERATION} ORDER BY op.source_start LIMIT 1""",
        key,
    ).fetchone()
    if pending is not None:
        raise OutstandingGeneration(pending["source_start"])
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


def _classify_affected_arrangements(
    connection: Connection, take_ids: tuple[str, ...]
) -> tuple[tuple[ArrangementRevision, ...], tuple[ArrangementRevision, ...]]:
    rows = connection.execute(
        """
        WITH removed_takes AS (
            SELECT value AS take_id FROM json_each(?)
        ), affected_arrangements AS (
            SELECT DISTINCT arrangement_id, arrangement_revision
            FROM registered_takes JOIN removed_takes USING (take_id)
        )
        SELECT arrangement_id, arrangement_revision, EXISTS (
            SELECT 1 FROM registered_takes AS survivor
            WHERE survivor.arrangement_id = affected.arrangement_id
              AND survivor.arrangement_revision = affected.arrangement_revision
              AND survivor.take_id NOT IN (SELECT take_id FROM removed_takes)
        ) OR EXISTS (
            SELECT 1 FROM approved_arrangements AS approved
            WHERE approved.arrangement_id = affected.arrangement_id
              AND approved.revision = affected.arrangement_revision
        ) AS keep_arrangement
        FROM affected_arrangements AS affected
        ORDER BY arrangement_id, arrangement_revision
        """,
        (dumps(take_ids),),
    )
    removed: list[ArrangementRevision] = []
    retained: list[ArrangementRevision] = []
    for arrangement_id, revision, keep_arrangement in rows:
        (retained if keep_arrangement else removed).append(
            ArrangementRevision(arrangement_id, revision)
        )
    return tuple(removed), tuple(retained)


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
