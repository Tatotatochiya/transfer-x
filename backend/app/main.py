import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.common import jobs as _jobs  # noqa: F401 — registers SchedulerJobRun
from app.world import models as _world_models  # noqa: F401 — registers WorldTeam before deals/service.py configures the mappers
from app.admin import router as admin_router
from app.marketing import router as marketing_router
from app.fx import router as fx_router
from app.ai import router as ai_router
from app.analytics import router as analytics_router
from app.ws import router as ws_router
from app.auth import router as auth_router
from app.clubs import router as clubs_router
from app.config import settings
from app.database import AsyncSessionLocal
from app.deals import router as deals_router
from app.deals import room_router as deal_room_router
from app.loans import router as loans_router
from app.enquiries import router as enquiries_router
from app.lite import router as lite_router
from app.notifications import router as notifications_router
from app.offers import router as offers_router
from app.feasibility import router as feasibility_router
from app.players import router as players_router
from app.routers import health, search as search_router
from app.deadline import router as deadline_router
from app.sales import router as sales_router
from app.scouting import router as scouting_router
from app.stats import router as stats_router
from app.vendor import router as vendor_router
from app.world import router as world_router
from app.fixtures import router as fixtures_router
from app.transfer_window import router as transfer_window_router
from app.mandates import router as mandates_router
from app.agents import router as agents_router
from app.agents import negotiation_messages_router
from app.audit import router as audit_router
from app.verification import router as verification_router
from app.valuation import router as valuation_router
from app.approvals import router as approvals_router
from app.dashboard import router as dashboard_router
from app.board import router as board_router  # after the models it reads are registered
from app.conversation import router as conversation_router
from app.monitoring import router as monitoring_router
from app.demo import journal as _demo_journal  # noqa: F401  (registers the demo change journal)
from app.common import rate_limit as _rate_limit, stored_files as _stored_files  # noqa: F401  (register their tables)
from app.demo import router as demo_router
from app.reminders import router as reminders_router

logger = logging.getLogger(__name__)

# TX-24: every job takes a Postgres advisory lock first (app/common/jobs.py).
from app.common.jobs import SingleInstanceScheduler  # noqa: E402

_scheduler = SingleInstanceScheduler()


async def _close_expired_sales_job() -> None:
    from app.sales.service import close_expired_sales

    async with AsyncSessionLocal() as db:
        try:
            async with db.begin():
                count = await close_expired_sales(db)
            if count:
                logger.info("Expired %d sales", count)
        except Exception:
            logger.exception("Error in close_expired_sales job")


async def _expire_stale_offers_job() -> None:
    from app.offers.service import expire_stale_offers

    async with AsyncSessionLocal() as db:
        try:
            async with db.begin():
                count = await expire_stale_offers(db)
            if count:
                logger.info("Expired %d offers", count)
        except Exception:
            logger.exception("Error in expire_stale_offers job")


async def _release_held_pushes_job() -> None:
    """Mobile notifications: send the pushes quiet hours held back."""
    from app.notifications.push import release_held_pushes, vapid_configured

    if not vapid_configured():
        return
    async with AsyncSessionLocal() as db:
        try:
            async with db.begin():
                count = await release_held_pushes(db, datetime.now(timezone.utc))
            if count:
                logger.info("Released %d held pushes", count)
        except Exception:
            logger.exception("Error in release_held_pushes job")


async def _notify_upcoming_events_job() -> None:
    from app.notifications.service import notify_upcoming_events

    async with AsyncSessionLocal() as db:
        try:
            async with db.begin():
                await notify_upcoming_events(db)
        except Exception:
            logger.exception("Error in notify_upcoming_events job")


async def _enrichment_sync_job() -> None:
    """TRA-67: daily sync of player valuations and wage data from external providers."""
    from app.enrichment.sync import sync_all_players

    async with AsyncSessionLocal() as db:
        try:
            async with db.begin():
                await sync_all_players(db)
        except Exception:
            logger.exception("Error in enrichment sync job")


async def _daily_digest_job() -> None:
    """Email each club decision-maker what is waiting on them, once a day.
    Hourly so a restart never skips a day; `last_digest_sent_at` keeps it to
    one each (notifications/digest.py)."""
    from app.notifications.digest import send_daily_digests

    async with AsyncSessionLocal() as db:
        try:
            sent = await send_daily_digests(db)
            if sent:
                logger.info("Daily digest: %s sent", sent)
        except Exception:
            logger.exception("Error in daily digest job")


async def _loan_lifecycle_job() -> None:
    """Return loans that have reached their end date, and warn on those about
    to. Without this a loan has no way to end on its own — which is why the
    loan UI was held back until this shipped."""
    from app.loans import service as loans_service

    async with AsyncSessionLocal() as db:
        try:
            async with db.begin():
                result = await loans_service.process_due_loans(db)
            if result["returned"] or result["ending_soon_warned"]:
                logger.info(
                    "Loan lifecycle: %s returned, %s warned",
                    result["returned"], result["ending_soon_warned"],
                )
        except Exception:
            logger.exception("Error in loan lifecycle job")


async def _refresh_watch_job() -> None:
    """Slack when the worker's 17:00 or 22:00 data refresh didn't run
    (monitoring/watch.py). The daily valuation recompute moved into that
    refresh (app/jobs/daily_refresh.py), so deploys no longer trigger it."""
    from app.monitoring import watch

    await watch.check()


async def _monitoring_retention_job() -> None:
    """Delete run logs, error events and request figures past retention."""
    from app.monitoring import retention

    counts = await retention.purge()
    if any(counts.values()):
        logger.info("Monitoring retention: %s", counts)


async def _execute_due_pre_contracts_job() -> None:
    """P1.2: complete CONFIRMED Bosman pre-contracts once their effective_date arrives."""
    from app.database import AsyncSessionLocal
    from app.deals.service import execute_due_pre_contracts

    async with AsyncSessionLocal() as db:
        n = await execute_due_pre_contracts(db)
        await db.commit()
    if n:
        logger.info("Auto-completed %d due pre-contract deal(s)", n)


async def _purge_contact_requests_job() -> None:
    """Delete website contact requests older than a year (marketing-page D8)."""
    from app.database import AsyncSessionLocal
    from app.marketing.service import purge_old

    async with AsyncSessionLocal() as db:
        n = await purge_old(db)
        await db.commit()
    if n:
        logger.info("Purged %d contact requests older than a year", n)


async def _demo_auto_reset_job() -> None:
    """Demo mode (app/demo): reset demo runs left open for two weeks."""
    from app.config import settings
    from app.database import AsyncSessionLocal
    from app.demo.service import auto_reset

    if not settings.demo_enabled:
        return
    async with AsyncSessionLocal() as db:
        n = await auto_reset(db)
    if n:
        logger.info("Demo auto-reset: %s run(s)", n)


async def _demo_house_clubs_job() -> None:
    """Demo mode: house clubs answer offers and do their side of deals in open demos (demo/house.py)."""
    from app.config import settings
    from app.database import AsyncSessionLocal
    from app.demo.house import tick

    if settings.demo_enabled:
        await tick(AsyncSessionLocal)


async def _execute_held_actions_job() -> None:
    """Lite L6 (ADR 0007): send the held actions whose undo window has
    closed, each in its own transaction, as the user who confirmed it."""
    from app.lite.held import due_ids, execute_one

    now = datetime.now(timezone.utc)
    try:
        async with AsyncSessionLocal() as db:
            ids = await due_ids(db, now)
        for action_id in ids:
            async with AsyncSessionLocal() as db:
                await execute_one(db, action_id, now)
    except Exception:
        logger.exception("Error in execute_held_actions job")


async def _push_summaries_and_fallbacks_job(which: str) -> None:
    """Mobile notifications phase 4: the morning summary push (every 15
    minutes) and the 30-minute email fallback (every 5)."""
    from app.notifications import push

    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        try:
            async with db.begin():
                if which == "summary":
                    if push.vapid_configured():
                        await push.send_morning_summaries(db, now)
                else:
                    await push.send_email_fallbacks(db, now)
        except Exception:
            logger.exception("Error in %s job", which)


async def _approval_expiry_job() -> None:
    """Phase 5 (club-team-roles): expire stale pending approvals and notify requesters."""
    from app.approvals.service import expire_stale_approvals

    async with AsyncSessionLocal() as db:
        try:
            async with db.begin():
                count = await expire_stale_approvals(db)
            if count:
                logger.info("Expired %d stale approvals", count)
        except Exception:
            logger.exception("Error in approval expiry job")


async def _expire_contracts_job() -> None:
    """End contracts past their last day and release their wages (review B-01)."""
    from app.players.contract_expiry import expire_contracts

    async with AsyncSessionLocal() as db:
        try:
            async with db.begin():
                count = await expire_contracts(db)
            if count:
                logger.info("Ended %d contracts that ran out", count)
        except Exception:
            logger.exception("Error in expire_contracts job")


async def _expire_mandates_job() -> None:
    """Expire mandates past their end_date (item 11 gap fix)."""
    from app.mandates.service import expire_mandates

    async with AsyncSessionLocal() as db:
        try:
            async with db.begin():
                count = await expire_mandates(db)
            if count:
                logger.info("Expired %d mandates", count)
        except Exception:
            logger.exception("Error in expire_mandates job")


async def _deal_sla_job() -> None:
    """Flag deals stuck PENDING_COMPLETION past their SLA deadline (item 5 gap fix)."""
    from app.deals.service import check_deal_sla_breaches

    async with AsyncSessionLocal() as db:
        try:
            async with db.begin():
                count = await check_deal_sla_breaches(db)
            if count:
                logger.info("Flagged %d deal(s) as SLA-breached", count)
        except Exception:
            logger.exception("Error in deal SLA job")


async def _expire_deals_job() -> None:
    """Deals collapse at the buying club's window close (product ADR 0014)."""
    from app.deals.service import expire_deals

    async with AsyncSessionLocal() as db:
        try:
            async with db.begin():
                count = await expire_deals(db)
            if count:
                logger.info("Collapsed %d deal(s) at their window's close", count)
        except Exception:
            logger.exception("Error in deal expiry job")


async def _real_world_alerts_job() -> None:
    """Tell clubs when API-Football has their players at other clubs
    (players/real_world.py). Hourly; a club hears again only when the list
    of its moved players grows."""
    from app.players.real_world import alert_clubs

    async with AsyncSessionLocal() as db:
        try:
            told = await alert_clubs(db)
            await db.commit()
            if told:
                logger.info("Real-world move alerts checked for %d clubs", told)
        except Exception:
            logger.exception("Error in real-world alerts job")


async def _move_reminders_job() -> None:
    """Move reminders (docs/feature_spec/move-reminders D6): at 3 and 7 days
    without movement, remind whoever holds the move."""
    from app.reminders.service import send_automatic

    async with AsyncSessionLocal() as db:
        try:
            sent = await send_automatic(db)
            await db.commit()
            if sent:
                logger.info("Automatic move reminders sent: %d", sent)
        except Exception:
            logger.exception("Error in move reminders job")


async def _deadline_reminders_job() -> None:
    """Deadline-day mode: push each club with transfers open at 24, 6 and 2
    hours before the window closes (once each)."""
    from app.deadline.service import send_reminders

    async with AsyncSessionLocal() as db:
        try:
            told = await send_reminders(db)
            await db.commit()
            if told:
                logger.info("Deadline reminders sent to %d clubs", told)
        except Exception:
            logger.exception("Error in deadline reminders job")


async def _window_opened_job() -> None:
    """When a transfer window opens, tell the clubs whose deals were waiting
    for it that they can complete them (transfer_window/service.py)."""
    from app.transfer_window.service import notify_opened_windows

    async with AsyncSessionLocal() as db:
        try:
            count = await notify_opened_windows(db)
            await db.commit()
            if count:
                logger.info("Told clubs %d deal(s) can complete now their window is open", count)
        except Exception:
            logger.exception("Error in window opened job")


async def _client_alerts_job() -> None:
    """TRA-134: scan agent rosters for contract-expiry, valuation-change, and club-interest alerts."""
    from app.mandates.alerts_service import check_and_create_alerts

    async with AsyncSessionLocal() as db:
        try:
            async with db.begin():
                count = await check_and_create_alerts(db)
            if count:
                logger.info("Created %d client alerts", count)
        except Exception:
            logger.exception("Error in client alerts job")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup. Each interval job gets an explicit next_run_time so the first
    # execution fires promptly after startup rather than at now + interval.
    # Without this a 24h job never runs unless the process survives 24 unbroken
    # hours, which effectively means never in development (constant restarts)
    # and unreliably in production (any deploy or crash resets the clock).
    _scheduler.add_job(
        _close_expired_sales_job, "interval", minutes=1, id="close_expired_sales",
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=3),
    )
    _scheduler.add_job(
        _expire_stale_offers_job, "interval", minutes=5, id="expire_stale_offers",
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=3),
    )
    _scheduler.add_job(
        _expire_deals_job, "interval", minutes=5, id="expire_deals",
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=20),
    )
    # Every 2 seconds: a held Lite action goes out within ~2s of its undo
    # window closing. One instance at a time, so an action is never sent twice.
    _scheduler.add_job(
        _execute_held_actions_job, "interval", seconds=2, id="execute_held_actions",
        max_instances=1, coalesce=True,
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=10),
    )
    _scheduler.add_job(
        _push_summaries_and_fallbacks_job, "interval", minutes=15, id="morning_summary", args=["summary"],
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=40),
    )
    _scheduler.add_job(
        _push_summaries_and_fallbacks_job, "interval", minutes=5, id="email_fallback", args=["fallback"],
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=45),
    )
    _scheduler.add_job(
        _release_held_pushes_job, "interval", minutes=5, id="release_held_pushes",
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=20),
    )
    _scheduler.add_job(
        _notify_upcoming_events_job, "interval", hours=1, id="notify_upcoming_events",
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=5),
    )
    _scheduler.add_job(
        _enrichment_sync_job, "interval", hours=24, id="enrichment_sync",
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=10),
    )
    _scheduler.add_job(
        _refresh_watch_job, "interval", hours=1, id="refresh_watch",
        next_run_time=datetime.now(timezone.utc) + timedelta(minutes=2),
    )
    _scheduler.add_job(
        _monitoring_retention_job, "interval", hours=24, id="monitoring_retention",
        next_run_time=datetime.now(timezone.utc) + timedelta(minutes=5),
    )
    _scheduler.add_job(
        _purge_contact_requests_job, "interval", hours=24, id="purge_contact_requests",
        next_run_time=datetime.now(timezone.utc) + timedelta(minutes=3),
    )
    _scheduler.add_job(
        _demo_house_clubs_job, "interval", seconds=5, id="demo_house_clubs", max_instances=1,
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=15),
    )
    _scheduler.add_job(
        _demo_auto_reset_job, "interval", hours=24, id="demo_auto_reset",
        next_run_time=datetime.now(timezone.utc) + timedelta(minutes=7),
    )
    _scheduler.add_job(
        _client_alerts_job, "interval", hours=6, id="client_alerts",
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=10),
    )
    _scheduler.add_job(
        _approval_expiry_job, "interval", hours=1, id="approval_expiry",
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=10),
    )
    _scheduler.add_job(
        _expire_mandates_job, "interval", hours=24, id="expire_mandates",
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=10),
    )
    _scheduler.add_job(
        _real_world_alerts_job, "interval", hours=1, id="real_world_alerts",
        next_run_time=datetime.now(timezone.utc) + timedelta(minutes=3),
    )
    _scheduler.add_job(
        _deadline_reminders_job, "interval", minutes=15, id="deadline_reminders",
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=50),
    )
    _scheduler.add_job(
        _move_reminders_job, "interval", hours=1, id="move_reminders",
        next_run_time=datetime.now(timezone.utc) + timedelta(minutes=5),
    )
    _scheduler.add_job(
        _window_opened_job, "interval", minutes=15, id="window_opened",
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=55),
    )
    _scheduler.add_job(
        _deal_sla_job, "interval", hours=24, id="deal_sla",
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=10),
    )
    _scheduler.add_job(
        _execute_due_pre_contracts_job, "interval", hours=24, id="execute_due_pre_contracts",
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=25),
    )
    # After the pre-contracts due today, which end the old contract themselves.
    _scheduler.add_job(
        _expire_contracts_job, "interval", hours=24, id="expire_contracts",
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=90),
    )
    _scheduler.add_job(
        _loan_lifecycle_job, "interval", hours=24, id="loan_lifecycle",
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=10),
    )
    _scheduler.add_job(
        _daily_digest_job, "interval", hours=1, id="daily_digest",
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=20),
    )
    # The admin Health page shows when each job last ran (app/common/jobs.py).
    from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_EXECUTED, EVENT_JOB_SUBMITTED

    from app.common.jobs import on_job_event, on_job_submitted

    _scheduler.add_listener(on_job_event, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)
    _scheduler.add_listener(on_job_submitted, EVENT_JOB_SUBMITTED)
    _scheduler.start()
    logger.info("APScheduler started")

    # TX-06: copy deal documents still on this container's disk into Postgres.
    try:
        from app.common import stored_files
        from app.database import AsyncSessionLocal
        from app.deals.room_service import _UPLOAD_ROOT

        async with AsyncSessionLocal() as _db:
            moved = await stored_files.import_disk_files(_db, _UPLOAD_ROOT)
        if moved:
            logger.info("Copied %d deal documents from disk into Postgres", moved)
    except Exception:
        logger.exception("Couldn't copy deal documents from disk")

    # Monitoring (docs/feature_spec/scheduled-data-refresh.md): error
    # tracking, run logs for manual refreshes, and per-minute request health.
    import asyncio

    from app.monitoring import errors as _errors
    from app.monitoring import requests as _requests
    from app.monitoring.runs import install_log_capture

    _errors.install()
    install_log_capture()
    background = [asyncio.create_task(_errors.writer_loop()), asyncio.create_task(_requests.flush_loop())]
    yield
    # Shutdown
    _scheduler.shutdown(wait=False)
    for task in background:
        task.cancel()
    try:
        await _requests.flush(everything=True)
        await _errors.drain()
    except Exception:
        logger.exception("Couldn't write the last monitoring data")
    logger.info("APScheduler stopped")


app = FastAPI(
    title="TransferEx API",
    version="0.1.0",
    lifespan=lifespan,
)

from app.monitoring.requests import MonitoringMiddleware  # noqa: E402

app.add_middleware(MonitoringMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=settings.cors_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Global exception handlers ─────────────────────────────────────────────────


@app.exception_handler(404)
async def not_found_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": "Not found"})


@app.exception_handler(500)
async def server_error_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error"},
    )


# ── Routers ───────────────────────────────────────────────────────────────────

app.include_router(health.router)
app.include_router(fx_router.router)
app.include_router(search_router.router)
app.include_router(deadline_router.router)
app.include_router(auth_router.router, prefix="/auth")
app.include_router(marketing_router.router)
app.include_router(clubs_router.router, prefix="/clubs")
app.include_router(players_router.router, prefix="/players")
app.include_router(feasibility_router.router, prefix="/players")
app.include_router(sales_router.router, prefix="")
app.include_router(offers_router.router, prefix="")
app.include_router(deals_router.router, prefix="")
app.include_router(deal_room_router.router, prefix="")
app.include_router(loans_router.router, prefix="")
app.include_router(enquiries_router.router, prefix="")
app.include_router(lite_router.router, prefix="")
app.include_router(scouting_router.router)
app.include_router(notifications_router.router)
app.include_router(stats_router.router)
app.include_router(vendor_router.router)
app.include_router(world_router.router)
app.include_router(admin_router.router)
app.include_router(monitoring_router.router)
app.include_router(analytics_router.router)
app.include_router(fixtures_router.router)
app.include_router(transfer_window_router.router)
app.include_router(ws_router.router)
app.include_router(ai_router)
app.include_router(mandates_router.router, prefix="/mandates")
app.include_router(agents_router.router, prefix="/agents")
app.include_router(negotiation_messages_router.router, prefix="")
app.include_router(audit_router.router, prefix="")
app.include_router(verification_router.router, prefix="")
app.include_router(valuation_router.router, prefix="/valuation")
app.include_router(approvals_router.router, prefix="")
app.include_router(dashboard_router.router, prefix="")
app.include_router(board_router.router)
app.include_router(conversation_router.router)
app.include_router(demo_router.router)
app.include_router(reminders_router.router)
