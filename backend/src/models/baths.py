from uuid import uuid4

from psycopg.types.json import Jsonb


PLAN = ("id, run_id, label, capacity_ml, tolerance_pct, buffer_ml, members_total, "
        "conforming_members, state, stop_reason, planned_ml, target_ml, mixed_ml, opened_at, created_at")
SCREEN = "screen_id, estimate_ml, status, actual_ml, updated_at"
EVENT = "e.id, e.kind, e.amount_ml, e.request_key, e.details, e.created_at, u.username AS actor"
EVENT_FROM = "bath_events e LEFT JOIN users u ON u.id=e.actor_id"


def insert_plan(conn, run_id, data, planned_ml, buffer_ml, members_total, actor_id):
    created = conn.execute(
        f"""INSERT INTO bath_plans(id, run_id, label, capacity_ml, tolerance_pct, buffer_ml,
            members_total, conforming_members, planned_ml, target_ml, created_by)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT(run_id, label) DO NOTHING RETURNING {PLAN}""",
        (uuid4(), run_id, data.label, data.capacity_ml, data.tolerance_pct, buffer_ml,
         members_total, members_total, planned_ml, planned_ml, actor_id),
    ).fetchone()
    if created:
        return created, True
    existing = conn.execute(
        f"SELECT {PLAN} FROM bath_plans WHERE run_id=%s AND label=%s", (run_id, data.label),
    ).fetchone()
    return existing, False


def retrieve_plan(conn, plan_id, lock=False):
    tail = " FOR UPDATE" if lock else ""
    return conn.execute(f"SELECT {PLAN} FROM bath_plans WHERE id=%s{tail}", (plan_id,)).fetchone()


def list_plans(conn, run_id, state, limit, offset):
    query = f"SELECT {PLAN} FROM bath_plans"
    clauses, args = [], []
    if run_id is not None:
        clauses.append("run_id=%s")
        args.append(run_id)
    if state is not None:
        clauses.append("state=%s")
        args.append(state)
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    return conn.execute(
        query + " ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s", (*args, limit, offset),
    ).fetchall()


def update_progress(conn, plan_id, target_ml, conforming):
    conn.execute(
        "UPDATE bath_plans SET target_ml=%s, conforming_members=%s WHERE id=%s",
        (target_ml, conforming, plan_id),
    )


def stop(conn, plan_id, reason, target_ml, conforming):
    conn.execute(
        "UPDATE bath_plans SET state='stopped', stop_reason=%s, target_ml=%s, conforming_members=%s WHERE id=%s",
        (reason, target_ml, conforming, plan_id),
    )


def record_mix(conn, plan_id, mixed_ml):
    conn.execute(
        "UPDATE bath_plans SET mixed_ml=%s, opened_at=COALESCE(opened_at, now()) WHERE id=%s",
        (mixed_ml, plan_id),
    )


def insert_screens(conn, plan_id, batch):
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO bath_screens(plan_id, screen_id, estimate_ml, member_strip_ml) VALUES (%s,%s,%s,%s)",
            [(plan_id, record["id"], record["predicted_strip_ml"], Jsonb(members)) for record, members in batch],
        )


def retrieve_screen(conn, plan_id, screen_id):
    return conn.execute(
        f"SELECT {SCREEN} FROM bath_screens WHERE plan_id=%s AND screen_id=%s",
        (plan_id, screen_id),
    ).fetchone()


def mark_done(conn, plan_id, screen_id, actual_ml):
    conn.execute(
        "UPDATE bath_screens SET status='done', actual_ml=%s, updated_at=now() "
        "WHERE plan_id=%s AND screen_id=%s",
        (actual_ml, plan_id, screen_id),
    )


def drop_pending(conn, plan_id):
    return conn.execute(
        "UPDATE bath_screens SET status='dropped', updated_at=now() WHERE plan_id=%s AND status='pending'",
        (plan_id,),
    ).rowcount


def screens(conn, plan_id):
    return conn.execute(
        "SELECT screen_id, estimate_ml, member_strip_ml, status, actual_ml "
        "FROM bath_screens WHERE plan_id=%s ORDER BY screen_id",
        (plan_id,),
    ).fetchall()


def list_screens(conn, plan_id, status, limit, offset):
    query = f"SELECT {SCREEN} FROM bath_screens WHERE plan_id=%s"
    args = [plan_id]
    if status is not None:
        query += " AND status=%s"
        args.append(status)
    return conn.execute(
        query + " ORDER BY screen_id LIMIT %s OFFSET %s", (*args, limit, offset),
    ).fetchall()


def screen_counts(conn, plan_id):
    rows = conn.execute(
        "SELECT status, count(*) AS n FROM bath_screens WHERE plan_id=%s GROUP BY status", (plan_id,),
    ).fetchall()
    counts = {"pending": 0, "done": 0, "dropped": 0}
    for row in rows:
        counts[row["status"]] = row["n"]
    counts["total"] = sum(counts.values())
    return counts


def add_event(conn, plan_id, kind, actor_id, amount_ml=None, key=None, details=None):
    conn.execute(
        "INSERT INTO bath_events(plan_id, kind, amount_ml, request_key, actor_id, details) "
        "VALUES (%s,%s,%s,%s,%s,%s)",
        (plan_id, kind, amount_ml, key, actor_id, Jsonb(details or {})),
    )


def event_by_key(conn, plan_id, key):
    return conn.execute(
        f"SELECT {EVENT} FROM {EVENT_FROM} WHERE e.plan_id=%s AND e.request_key=%s",
        (plan_id, key),
    ).fetchone()


def list_events(conn, plan_id, limit, offset):
    return conn.execute(
        f"SELECT {EVENT} FROM {EVENT_FROM} WHERE e.plan_id=%s ORDER BY e.id LIMIT %s OFFSET %s",
        (plan_id, limit, offset),
    ).fetchall()
