"""TRA-44 — email delivery for high-value notification types.

Uses stdlib smtplib (blocking) run in a worker thread so it never blocks the
event loop; callers fire this as `asyncio.create_task(...)` and don't await
the result. If SMTP isn't configured (no SMTP_HOST), sends are skipped —
this is the expected state for local/dev environments.
"""

import asyncio
import html
import logging
import smtplib
import uuid
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.config import settings
from app.notifications.models import NotificationType

logger = logging.getLogger(__name__)

# Curated per TRA-44/76 — not every notification type warrants an email.
EMAIL_ENABLED_TYPES = {
    NotificationType.OFFER_RECEIVED,
    NotificationType.OFFER_ACCEPTED,
    NotificationType.OFFER_REJECTED,
    NotificationType.DEAL_COMPLETED,
    NotificationType.OFFER_EXPIRING,
    NotificationType.REPRESENTATION_STARTED,
    NotificationType.INSTALMENT_DUE,
    NotificationType.DEAL_CLAUSE_TRIGGERED,
    # Each of these puts the next move with the recipient, and a club that
    # visits a few times a week would otherwise not know until it looked.
    NotificationType.OFFER_COUNTERED,
    NotificationType.APPROVAL_REQUESTED,
    NotificationType.MOVE_REMINDER,
    # Escalations (MOVE_ESCALATED to the holder, MOVE_STALLED to the people
    # told) are in-app and push only for now (2026-11-14): on the shared demo
    # environment they reach seeded agents' addresses, some of which look
    # like real companies' domains.
    NotificationType.DEAL_PERSONAL_TERMS_SENT,
}


def _action_buttons(actions: list[tuple[str, str]] | None) -> str:
    """One-tap decisions (Lite L8): the first is the suggested one. Each
    opens a confirm page; nothing happens until the recipient confirms."""
    if not actions:
        return ""
    out = []
    for i, (label, url) in enumerate(actions):
        style = ("background:#2563eb;color:#ffffff;" if i == 0 else "background:#ffffff;color:#0f172a;border:1px solid #cbd5e1;")
        out.append(
            f'<a href="{html.escape(url)}" style="display:inline-block;margin:12px 8px 0 0;padding:9px 16px;'
            f'{style}text-decoration:none;border-radius:8px;font-weight:600;font-size:14px;">{html.escape(label)}</a>'
        )
    return "<div>" + "".join(out) + "</div>"


# A figure in a symbol or a currency code, either side, with an optional
# size ("m", "million", "bn", "k") and "/wk" or "per week" (TX-28: "£15
# million" and "GBP 15m" got through before).
_SIZE = r"(?:\s?(?:k|m|bn|b|million|billion|thousand)\b)?"
_WEEK = r"(?:\s?(?:/\s?(?:wk|week)|(?:a|per)\s(?:week|wk))\b)?"
_AMOUNT_RE = None


def _amount_re():
    import re

    global _AMOUNT_RE
    if _AMOUNT_RE is None:
        number = r"\d[\d,]*(?:\.\d+)?"
        _AMOUNT_RE = re.compile(
            rf"(?:[£€$]\s?{number}{_SIZE}|\b(?:GBP|EUR|USD)\s?{number}{_SIZE}|\b{number}{_SIZE}\s?(?:GBP|EUR|USD)\b){_WEEK}",
            re.IGNORECASE,
        )
    return _AMOUNT_RE


def _scrub_subject_amounts(text: str) -> str:
    """P3.3: strip currency figures (£15m, £50,000, €20M, "£15 million",
    "GBP 15m") from email subjects so lock-screen and inbox previews never
    expose confidential fees."""
    return " ".join(_amount_re().sub("an updated figure", text).split())


# TX-28: inboxes and lock screens show the first text of the body after the
# subject. This hidden line comes first, so they show it instead of a fee.
PREVIEW_LINE = "You have an update on TransferEx. Open it to see the details."


def _preheader(text: str = PREVIEW_LINE) -> str:
    return (
        '<div style="display:none;max-height:0;overflow:hidden;opacity:0;color:transparent;mso-hide:all;">'
        f"{html.escape(text)}{'&#8204;&nbsp;' * 40}</div>"
    )


def _render_html(message: str, link: str | None, actions: list[tuple[str, str]] | None = None) -> str:
    button = (
        f'<a href="{html.escape(link)}" style="display:inline-block;margin-top:20px;padding:10px 20px;'
        f'background:#10b981;color:#ffffff;text-decoration:none;border-radius:8px;'
        f'font-weight:600;">View in TransferEx</a>'
        if link else ""
    )
    return _wrap(
        f'<p style="margin:0;color:#0f172a;font-size:15px;line-height:1.6;">{html.escape(message)}</p>'
        f"{_action_buttons(actions)}{button}"
    )


def render_digest_html(lines: list[tuple], dashboard_url: str, briefing: dict | None = None) -> str:
    """The daily digest: one row per thing waiting on the recipient, each
    linking straight to it. `lines` are (text, url). `briefing`, when the AI
    assistant is available, opens the email with the day's headline and the
    one thing to focus on."""
    # A line is (text, url) or (text, url, one-tap decision buttons).
    rows = "".join(
        f'<tr><td style="padding:10px 0;border-bottom:1px solid #eef0f3;">'
        f'<a href="{html.escape(line[1])}" style="color:#0f172a;text-decoration:none;font-size:14px;'
        f'line-height:1.5;">{html.escape(line[0])} &rarr;</a>'
        f"{_action_buttons(line[2] if len(line) > 2 else None)}</td></tr>"
        for line in lines
    )
    button = (
        f'<a href="{html.escape(dashboard_url)}" style="display:inline-block;margin-top:20px;'
        f'padding:10px 20px;background:#10b981;color:#ffffff;text-decoration:none;'
        f'border-radius:8px;font-weight:600;">Open your dashboard</a>'
    )
    intro = ""
    if briefing and briefing.get("headline"):
        intro = (
            f'<p style="margin:0 0 6px;color:#0f172a;font-size:15px;line-height:1.5;">{html.escape(briefing["headline"])}</p>'
            + (
                f'<p style="margin:0 0 20px;color:#334155;font-size:14px;line-height:1.5;">'
                f'<strong>Today&rsquo;s focus:</strong> {html.escape(briefing["focus"])}</p>'
                if briefing.get("focus") else ""
            )
        )
    return _wrap(
        intro
        + '<p style="margin:0 0 8px;color:#0f172a;font-size:15px;font-weight:600;">'
        "Waiting on you</p>"
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{rows}</table>'
        f"{button}"
    )


def _wrap(inner_html: str) -> str:
    return f"""\
<!doctype html>
<html>
  <body style="margin:0;padding:0;background:#f4f4f5;font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;">
    {_preheader()}
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="padding:32px 0;">
      <tr>
        <td align="center">
          <table role="presentation" width="480" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:12px;overflow:hidden;">
            <tr>
              <td style="background:#14171f;padding:20px 28px;">
                <span style="color:#ffffff;font-size:18px;font-weight:800;letter-spacing:-0.02em;">Transfer<span style="color:#2dd4bf;">Ex</span></span>
              </td>
            </tr>
            <tr>
              <td style="padding:28px;">
                {inner_html}
              </td>
            </tr>
            <tr>
              <td style="padding:16px 28px;border-top:1px solid #e5e7eb;">
                <p style="margin:0;color:#9ca3af;font-size:12px;">
                  You're receiving this because of your TransferEx notification preferences.
                </p>
              </td>
            </tr>
          </table>
        </td>
      </tr>
    </table>
  </body>
</html>
"""


def _send_sync(to_email: str, subject: str, html_body: str) -> None:
    if not settings.smtp_host:
        logger.info("SMTP not configured — skipping email to %s (%s)", to_email, subject)
        return

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{settings.smtp_from_name} <{settings.smtp_from_email}>"
    msg["To"] = to_email
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
        if settings.smtp_use_tls:
            server.starttls()
        if settings.smtp_user:
            server.login(settings.smtp_user, settings.smtp_password or "")
        server.send_message(msg)


async def send_staff_invitation_email(
    to_email: str, club_name: str, role: str, accept_url: str
) -> None:
    """TRA-86: fire-and-forget invitation email. No-ops without SMTP_HOST —
    the create response returns the accept URL once so the owner can share it
    manually in dev (D6). Never logs the URL (it embeds the raw token)."""
    try:
        message = (
            f"{club_name} has invited you to join their TransferEx team as "
            f"{role.replace('_', ' ').title()}. The link expires in 7 days."
        )
        html = _render_html(message, accept_url)
        await asyncio.to_thread(
            _send_sync, to_email, f"TransferEx — {club_name} team invitation", html
        )
    except Exception:
        logger.exception("Failed to send staff invitation email")


async def send_player_invitation_email(to_email: str, player_name: str, inviter: str, accept_url: str) -> None:
    """Fire-and-forget player invitation. `inviter` is his club's name, "your
    agent …" or "TransferEx". Never logs the URL (it embeds the raw token)."""
    try:
        message = (
            f"{inviter[:1].upper()}{inviter[1:]} has invited you, {player_name}, to TransferEx. With your own "
            "account you review and accept the personal terms offered to you. The link expires in 7 days."
        )
        await asyncio.to_thread(
            _send_sync, to_email, f"TransferEx — {inviter[:1].upper()}{inviter[1:]} invites you", _render_html(message, accept_url)
        )
    except Exception:
        logger.exception("Failed to send player invitation email")


async def send_club_invitation_email(to_email: str, club_name: str, accept_url: str) -> None:
    """Fire-and-forget club invitation. Never logs the URL (it embeds the raw
    token)."""
    try:
        message = (
            f"You're invited to bring {club_name} onto TransferEx. Set a password to "
            "create your club's account. The link expires in 7 days."
        )
        await asyncio.to_thread(
            _send_sync, to_email, f"TransferEx — {club_name} is invited", _render_html(message, accept_url)
        )
    except Exception:
        logger.exception("Failed to send club invitation email")


async def send_password_reset_email(to_email: str, reset_url: str) -> None:
    """Fire-and-forget password reset link (admin panel). Never logs the URL
    (it embeds the raw token)."""
    try:
        message = (
            "TransferEx staff have sent you a link to choose a new password. "
            "It works once and expires in 24 hours. If you didn't ask for this, "
            "you can ignore this email; your password stays as it is."
        )
        await asyncio.to_thread(
            _send_sync, to_email, "TransferEx — choose a new password", _render_html(message, reset_url)
        )
    except Exception:
        logger.exception("Failed to send password reset email")


async def send_two_factor_reset_email(to_email: str) -> None:
    """Fire-and-forget: tells the person staff turned their two-factor off,
    so a reset they didn't ask for doesn't go unnoticed."""
    try:
        message = (
            "TransferEx staff have turned off two-factor sign-in on your account and signed you out "
            "everywhere. Sign in with your password and set two-factor up again in Account settings. "
            "If you didn't ask for this, contact TransferEx straight away."
        )
        await asyncio.to_thread(
            _send_sync, to_email, "TransferEx — two-factor sign-in was reset",
            _render_html(message, f"{settings.frontend_base_url}/login"),
        )
    except Exception:
        logger.exception("Failed to send two-factor reset email")


async def send_unread_messages_email(to_email: str, count: int, player: str | None, path: str) -> None:
    """Messages still unread after half an hour. Never says what they say or
    who wrote them (conversation/unread_emails.py). No player: a question
    from a colleague that isn't about one."""
    try:
        about = f"about {player}" if player else "from a colleague"
        what = "an unread message" if count == 1 else f"{count} unread messages"
        await asyncio.to_thread(
            _send_sync, to_email, f"TransferEx — you have {what}",
            _render_html(f"You have {what} {about}. Open the conversation to read and reply.",
                         f"{settings.frontend_base_url}{path}"),
        )
    except Exception:
        logger.exception("Failed to send unread messages email")


async def maybe_send_notification_email(
    recipient_user_id: uuid.UUID,
    type_: NotificationType,
    message: str,
    link: str | None,
) -> None:
    """Fire-and-forget email send. Opens its own DB session — must not share
    a session with the caller's request-scoped transaction."""
    if type_ not in EMAIL_ENABLED_TYPES:
        return

    try:
        from sqlalchemy import select

        from app.auth.models import User
        from app.database import AsyncSessionLocal

        actions = None
        async with AsyncSessionLocal() as db:
            user = await db.get(User, recipient_user_id)
            to_email = user.email if user else None
            # An offer waiting on them: one-tap decisions (Lite L8). Only when
            # the email really goes out, so no token is issued for nothing.
            if (to_email and settings.smtp_host and link and link.startswith("/offers/")
                    and type_ in (NotificationType.OFFER_RECEIVED, NotificationType.OFFER_COUNTERED)):
                try:
                    from app.lite.email_actions import offer_buttons

                    actions = await offer_buttons(db, user, uuid.UUID(link.split("/")[2].split("?")[0]))
                    await db.commit()
                except Exception:
                    logger.exception("No one-tap buttons for user %s's email", recipient_user_id)
                    actions = None

        if not to_email:
            return

        full_link = f"{settings.frontend_base_url}{link}" if link else None
        html_body = _render_html(message, full_link, actions)
        subject = f"TransferEx — {_scrub_subject_amounts(message)}"
        await asyncio.to_thread(_send_sync, to_email, subject, html_body)
    except Exception:
        logger.exception("Failed to send notification email to user %s", recipient_user_id)
