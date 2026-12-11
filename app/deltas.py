from app.errors import Conflict
from app.inventory import change_number
from app.jsoncodec import integer
from app.releases import active

STATUS_WITHDRAWN = "withdrawn"
STATUS_PUBLISHED = "published"
STATUS_PENDING = "pending"


def change_status(withdrawn, printed):
    """Marker for one change row in the handover list.

    ``printed`` means this exact version (document and sequence) was included in the
    live main volume. A withdrawn change was retracted. Anything else was never set
    on the press for the current volume and therefore awaits composition.
    """
    if withdrawn:
        return STATUS_WITHDRAWN
    return STATUS_PUBLISHED if printed else STATUS_PENDING


def changes_page(db, after, ceiling=None, limit=25):
    cursor = integer(after, "after")
    limit = integer(limit, "limit", 1, 100)
    head = change_number(db)
    ceiling = head if ceiling is None else integer(ceiling, "ceiling")
    if cursor > ceiling or ceiling > head:
        raise Conflict("Change cursor does not belong to this draft")
    published = active(db)
    # Status is derived from the same read snapshot as this page, so the volume
    # generation on the list always belongs together with the sheet markers.
    generation = published["generation"] if published else 0
    published_water = published["high_water"] if published else 0
    events = db.execute(
        "SELECT c.change_no, c.document_id, c.sequence, c.withdrawn, "
        "EXISTS(SELECT 1 FROM release_documents AS d WHERE d.generation=? "
        "AND d.document_id=c.document_id AND d.sequence=c.sequence) AS printed "
        "FROM changes AS c WHERE c.change_no>? AND c.change_no<=? "
        "ORDER BY c.change_no LIMIT ?",
        (generation, cursor, ceiling, limit + 1),
    ).fetchall()
    row_status = lambda row: change_status(bool(row["withdrawn"]), bool(row["printed"]))
    page = [{"change": row["change_no"], "id": row["document_id"], "sequence": row["sequence"],
             "withdrawn": bool(row["withdrawn"]), "after_publication": row["change_no"] > published_water,
             "status": row_status(row)}
            for row in events[:limit]]
    return {"changes": page, "after": page[-1]["change"] if page else cursor,
            "ceiling": ceiling, "has_more": len(events) > limit,
            "published_generation": generation}
