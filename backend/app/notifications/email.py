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


# The app's own look (frontend/src/index.css, light theme): square corners, one
# accent colour. Written out here because email clients ignore stylesheets.
_PAGE, _SURFACE, _BORDER, _INPUT_BORDER = "#f7f8fa", "#ffffff", "#e4e7ec", "#d0d5dd"
_TEXT, _TEXT_SECONDARY, _TEXT_MUTED = "#14171f", "#475467", "#667085"
_ACCENT, _BRAND = "#215fbc", "#0b7a69"
_FONT = "Inter,-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"


def _button(label: str, url: str, *, primary: bool = True) -> str:
    look = (f"background:{_ACCENT};color:#ffffff;border:1px solid {_ACCENT};" if primary
            else f"background:{_SURFACE};color:{_TEXT};border:1px solid {_INPUT_BORDER};")
    return (f'<a href="{html.escape(url)}" style="display:inline-block;margin:0 8px 8px 0;padding:10px 18px;{look}'
            f'text-decoration:none;font-weight:600;font-size:15px;line-height:20px;">{html.escape(label)}</a>')


# The email names the player and the club; its subject, which a lock screen
# shows, doesn't.
SUBJECTS = {NotificationType.OFFER_COUNTERED: "An offer is waiting for your answer"}


def _action_buttons(actions: list[tuple[str, str]] | None) -> str:
    """One-tap decisions (Lite L8): the first is the suggested one. Each
    opens a confirm page; nothing happens until the recipient confirms."""
    if not actions:
        return ""
    return ('<div style="margin-top:16px;">'
            + "".join(_button(label, url, primary=i == 0) for i, (label, url) in enumerate(actions)) + "</div>")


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
    view = ""
    if link and actions:  # the decisions are the buttons, so this is only a link
        view = (f'<p style="margin:8px 0 0;"><a href="{html.escape(link)}" style="color:{_ACCENT};font-size:15px;'
                f'font-weight:600;text-decoration:none;">View in TransferEx</a></p>')
    elif link:
        view = f'<div style="margin-top:20px;">{_button("View in TransferEx", link)}</div>'
    return _wrap(
        f'<p style="margin:0;color:{_TEXT};font-size:15px;line-height:24px;">{html.escape(message)}</p>'
        f"{_action_buttons(actions)}{view}"
    )


def render_digest_html(lines: list[tuple], dashboard_url: str, briefing: dict | None = None) -> str:
    """The daily digest: one row per thing waiting on the recipient, each
    linking straight to it. `lines` are (text, url). `briefing`, when the AI
    assistant is available, opens the email with the day's headline and the
    one thing to focus on."""
    # A line is (text, url) or (text, url, one-tap decision buttons).
    rows = "".join(
        f'<tr><td style="padding:12px 0;border-bottom:1px solid {_BORDER};">'
        f'<a href="{html.escape(line[1])}" style="color:{_TEXT};text-decoration:none;font-size:15px;'
        f'line-height:24px;">{html.escape(line[0])} &rarr;</a>'
        f"{_action_buttons(line[2] if len(line) > 2 else None)}</td></tr>"
        for line in lines
    )
    button = f'<div style="margin-top:20px;">{_button("Open your dashboard", dashboard_url)}</div>'
    intro = ""
    if briefing and briefing.get("headline"):
        intro = (
            f'<p style="margin:0 0 6px;color:{_TEXT};font-size:15px;line-height:24px;">{html.escape(briefing["headline"])}</p>'
            + (
                f'<p style="margin:0 0 20px;color:{_TEXT_SECONDARY};font-size:15px;line-height:24px;">'
                f'<strong>Today&rsquo;s focus:</strong> {html.escape(briefing["focus"])}</p>'
                if briefing.get("focus") else ""
            )
        )
    return _wrap(
        intro
        + f'<p style="margin:0 0 4px;color:{_TEXT};font-size:17px;line-height:24px;font-weight:600;">'
        "Waiting on you</p>"
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{rows}</table>'
        f"{button}"
    )


def _wrap(inner_html: str) -> str:
    return f"""\
<!doctype html>
<html>
  <body style="margin:0;padding:0;background:{_PAGE};font-family:{_FONT};">
    {_preheader()}
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{_PAGE};">
      <tr>
        <td align="center" style="padding:32px 12px;">
          <!--[if mso]><table role="presentation" width="520" cellpadding="0" cellspacing="0"><tr><td><![endif]-->
          <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:{_SURFACE};border:1px solid {_BORDER};">
            <tr>
              <td style="padding:18px 28px;border-bottom:1px solid {_BORDER};">
                <span style="color:{_TEXT};font-size:20px;line-height:28px;font-weight:800;letter-spacing:-0.02em;">Transfer<span style="color:{_BRAND};">Ex</span></span>
              </td>
            </tr>
            <tr>
              <td style="padding:28px;">
                {inner_html}
              </td>
            </tr>
            <tr>
              <td style="padding:16px 28px;border-top:1px solid {_BORDER};">
                <p style="margin:0;color:{_TEXT_MUTED};font-size:13px;line-height:18px;">
                  You're receiving this because of your TransferEx notification preferences.
                </p>
              </td>
            </tr>
          </table>
          <!--[if mso]></td></tr></table><![endif]-->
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
        subject = f"TransferEx — {SUBJECTS.get(type_) or _scrub_subject_amounts(message)}"
        await asyncio.to_thread(_send_sync, to_email, subject, html_body)
    except Exception:
        logger.exception("Failed to send notification email to user %s", recipient_user_id)
