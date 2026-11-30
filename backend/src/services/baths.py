"""同批网版合槽: plan a shared tank from an approved run, then reconcile actuals and mixes."""
from src.database import pool
from src.domain import bath
from src.enums import BathState, Verdict
from src.errors import Problem
from src.models import audit, baths, reviews, runs


def create_plan(run_id, data, actor_id):
    with pool.connection() as conn:
        run = runs.retrieve(conn, run_id)
        if run is None:
            raise Problem(404, "run_missing", "Run was not found.")
        review = reviews.retrieve(conn, run_id)
        if review is None or review["verdict"] != Verdict.APPROVE:
            raise Problem(409, "release_not_approved", "Bath consolidation requires reviewer approval.")
        report = run["report"] or {}
        ensemble = report.get("ensemble") or {}
        records = (report.get("artifact") or {}).get("records") or []
        ids = ensemble.get("ids") or []
        member_rows = ensemble.get("member_strip_ml") or []
        members_total = ensemble.get("members")
        aligned = (
            records and member_rows and members_total
            and len(records) == len(ids) == len(member_rows)
            and all(record["id"] == released for record, released in zip(records, ids))
        )
        if not aligned:
            raise Problem(409, "ensemble_missing", "This run has no reusable ensemble output. Submit a new run.")
        batch = [(record, members) for record, members in zip(records, member_rows)
                 if record["bath_action"] == "combine_standard_batch"]
        if not batch:
            raise Problem(422, "no_standard_batch", "No released screens are marked combine_standard_batch.")
        if any(len(members) != members_total for _, members in batch):
            raise Problem(409, "ensemble_missing", "Ensemble output is inconsistent. Submit a new run.")
        buffer_ml = float(report["diagnostics"]["calibration_buffer_ml"])
        pending = [{"member_strip_ml": members, "status": "pending", "actual_ml": None} for _, members in batch]
        planned = bath.target_volume(pending, range(members_total), buffer_ml)
        if planned > data.capacity_ml:
            raise Problem(422, "bath_capacity_exceeded",
                          "The 90th percentile batch volume exceeds the tank limit.")
        plan, created = baths.insert_plan(conn, run_id, data, planned, buffer_ml, members_total, actor_id)
        if not created:
            if plan["capacity_ml"] != data.capacity_ml or plan["tolerance_pct"] != data.tolerance_pct:
                raise Problem(409, "plan_conflict", "That label already identifies a different plan for this run.")
            return {**plan, "screens": baths.screen_counts(conn, plan["id"])}
        baths.insert_screens(conn, plan["id"], batch)
        baths.add_event(conn, plan["id"], "plan", actor_id, amount_ml=planned,
                        details={"screens": len(batch), "capacity_ml": data.capacity_ml,
                                 "tolerance_pct": data.tolerance_pct})
        audit.record(conn, actor_id, "bath.planned", plan["id"],
                     {"run_id": str(run_id), "planned_ml": planned, "screens": len(batch)})
        return {**plan, "screens": baths.screen_counts(conn, plan["id"])}


def report_actual(plan_id, data, actor_id):
    with pool.connection() as conn:
        # The plan row lock serializes late actuals against mixes: first committed counts first.
        plan = baths.retrieve_plan(conn, plan_id, lock=True)
        if plan is None:
            raise Problem(404, "bath_missing", "Bath plan was not found.")
        screen = baths.retrieve_screen(conn, plan_id, data.screen_id)
        if screen is None:
            raise Problem(404, "screen_missing", "That screen is not part of this bath plan.")
        if screen["status"] == "done":
            if screen["actual_ml"] == data.actual_ml:
                return {**plan, "screens": baths.screen_counts(conn, plan_id)}
            raise Problem(409, "actual_conflict", "A different actual is already recorded for that screen.")
        if plan["state"] != BathState.OPEN:
            raise Problem(409, "bath_stopped", "The bath plan is stopped.")
        baths.mark_done(conn, plan_id, data.screen_id, data.actual_ml)
        screens = baths.screens(conn, plan_id)
        members = bath.conforming_members(screens, plan["tolerance_pct"])
        target = plan["target_ml"]
        stopped = None
        if not members:
            stopped = "no_conforming_members"
        else:
            target = bath.target_volume(screens, members, plan["buffer_ml"])
            if max(target, plan["mixed_ml"]) > plan["capacity_ml"]:
                stopped = "capacity_exceeded"
        baths.add_event(conn, plan_id, "actual", actor_id,
                        details={"screen_id": data.screen_id, "actual_ml": data.actual_ml,
                                 "conforming_members": len(members), "target_ml": target})
        if stopped:
            dropped = baths.drop_pending(conn, plan_id)
            baths.stop(conn, plan_id, stopped, target, len(members))
            baths.add_event(conn, plan_id, "stop", actor_id,
                            details={"reason": stopped, "dropped_screens": dropped, "target_ml": target})
            audit.record(conn, actor_id, "bath.stopped", plan_id, {"reason": stopped})
        else:
            baths.update_progress(conn, plan_id, target, len(members))
        audit.record(conn, actor_id, "bath.actual_recorded", plan_id,
                     {"screen_id": data.screen_id, "actual_ml": data.actual_ml})
        plan = baths.retrieve_plan(conn, plan_id)
        return {**plan, "screens": baths.screen_counts(conn, plan_id)}


def mix(plan_id, key, actor_id):
    with pool.connection() as conn:
        plan = baths.retrieve_plan(conn, plan_id, lock=True)
        if plan is None:
            raise Problem(404, "bath_missing", "Bath plan was not found.")
        existing = baths.event_by_key(conn, plan_id, key)
        if existing is not None:
            # A retry reusing its credential returns the recorded pour, never a duplicate.
            return {"event": existing, "plan": plan}
        if plan["state"] != BathState.OPEN:
            raise Problem(409, "bath_stopped", "The bath plan is stopped.")
        # Liquid already mixed stays in the tank; only the shortfall is topped up.
        amount = max(0, plan["target_ml"] - plan["mixed_ml"])
        mixed = plan["mixed_ml"] + amount
        baths.record_mix(conn, plan_id, mixed)
        baths.add_event(conn, plan_id, "mix", actor_id, amount_ml=amount, key=key,
                        details={"target_ml": plan["target_ml"], "mixed_ml": mixed})
        audit.record(conn, actor_id, "bath.mixed", plan_id, {"amount_ml": amount, "request_key": key})
        return {"event": baths.event_by_key(conn, plan_id, key), "plan": baths.retrieve_plan(conn, plan_id)}


def detail(plan_id):
    with pool.connection() as conn:
        plan = baths.retrieve_plan(conn, plan_id)
        if plan is None:
            raise Problem(404, "bath_missing", "Bath plan was not found.")
        return {**plan, "screens": baths.screen_counts(conn, plan_id)}


def list_plans(run_id, state, limit, offset):
    with pool.connection() as conn:
        return baths.list_plans(conn, run_id, state.value if state else None, limit, offset)


def list_screens(plan_id, status, limit, offset):
    with pool.connection() as conn:
        if baths.retrieve_plan(conn, plan_id) is None:
            raise Problem(404, "bath_missing", "Bath plan was not found.")
        return baths.list_screens(conn, plan_id, status.value if status else None, limit, offset)


def list_events(plan_id, limit, offset):
    with pool.connection() as conn:
        if baths.retrieve_plan(conn, plan_id) is None:
            raise Problem(404, "bath_missing", "Bath plan was not found.")
        return baths.list_events(conn, plan_id, limit, offset)
