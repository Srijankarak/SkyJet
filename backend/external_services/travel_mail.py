"""Render SkyJet messages and downloadable calendar events in Indian time."""
import os
import smtplib
import ssl
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import format_datetime
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode

from jinja2 import Environment, FileSystemLoader

from backend.utils.constants import KafkaEventTypes as Event

templates = Environment(loader=FileSystemLoader(Path(__file__).resolve().parents[1] / "templates"),
                        autoescape=True)

COPY = {
    Event.USER_REGISTERED: ("Welcome to SkyJet", "Your account is ready. Search flights across India and manage your trips."),
    Event.PASSWORD_RESET_REQUESTED: ("Reset your password", "Use this private link within one hour. If you did not request a reset, ignore this email."),
    Event.PASSWORD_CHANGED: ("Password changed", "Your SkyJet password has changed. Contact support if you did not make this change."),
    Event.BOOKING_CREATED: ("Booking confirmed", "Your itinerary is saved in My trips."),
    Event.BOOKING_CANCELLED: ("Booking cancelled", "Your trip was cancelled. Remove any saved calendar events for this booking."),
    Event.PAYMENT_SUCCESSFUL: ("Payment successful", "Your payment was recorded. Review your itinerary below."),
    Event.PAYMENT_FAILED: ("Payment failed", "The payment could not be completed. Check My trips for your booking status."),
    Event.REFUND_CONFIRMED: ("Refund confirmed", "The simulated payment for this cancelled itinerary has been reversed."),
    Event.DEPARTURE_REMINDER: ("Departure reminder", "Your flight is coming up. Check your departure details below."),
    Event.TICKET_UPLOADED: ("Ticket available", "Open My trips to view your ticket."),
}


def _ics_text(value):
    return (value.replace("\\", "\\\\").replace("\r", "").replace("\n", "\\n")
            .replace(",", "\\,").replace(";", "\\;"))


def calendar_file(booking_id, trip):
    def utc(dt):
        return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SkyJet//Trips//EN", "METHOD:PUBLISH"]
    for i, leg in enumerate(trip["legs"]):
        summary = ("Demo flight " if trip["demo"] else "Flight ") + leg["number"]
        summary += f' {leg["origin"]} to {leg["destination"]}'
        lines.extend(["BEGIN:VEVENT", f"UID:{booking_id}-{i}@skyjet.example",
                      "DTSTAMP:" + utc(datetime.now(timezone.utc)),
                      "DTSTART:" + utc(leg["start"]), "DTEND:" + utc(leg["end"]),
                      "SUMMARY:" + _ics_text(summary), "LOCATION:" + _ics_text(leg["origin"] + " airport"),
                      "DESCRIPTION:" + _ics_text("SkyJet booking " + trip["ref"]),
                      "BEGIN:VALARM", "TRIGGER:-PT3H", "ACTION:DISPLAY",
                      "DESCRIPTION:Flight departure in three hours", "END:VALARM", "END:VEVENT"])
    lines.append("END:VCALENDAR")
    return ("\r\n".join(lines) + "\r\n").encode()


def render(job, email, trip=None, token=None):
    base = os.getenv("FRONTEND_URL", "http://localhost:3228").rstrip("/")
    title, text = COPY[job.kind]
    action, link = "Explore flights", base
    if job.kind == Event.PASSWORD_RESET_REQUESTED:
        action = "Reset password"
        link = base + "/auth/reset-password?" + urlencode({"token": token})
    elif trip:
        action, link = "View booking", f"{base}/booking/success/{job.booking_id}"
        if trip["demo"]:
            title = "Demo | " + title
        if trip["demo"] and job.kind == Event.PAYMENT_SUCCESSFUL:
            action = "View demo ticket PDF"
            link = f"{base}/my/tickets/{job.booking_id}"
        if job.context.get("admin"):
            action, link = "View bookings", base + "/admin"
            title = "Admin | " + title
            text = "An update was recorded for this booking."
    msg = EmailMessage()
    msg["From"] = "SkyJet <" + os.getenv("MAIL_FROM", "notifications@skyjet.example") + ">"
    msg["To"] = email
    msg["Subject"] = title + (f' | {trip["ref"]}' if trip else " | SkyJet")
    msg["Message-ID"] = f'<{sha256(job.key.encode()).hexdigest()}@skyjet.example>'
    msg["Date"] = format_datetime(datetime.now(timezone.utc))
    plain = [title, text]
    if trip:
        plain.extend([trip["ref"], trip["amount"]])
        for leg in trip["legs"]:
            plain.append(f'{leg["number"]} {leg["origin"]} to {leg["destination"]} {leg["start"]:%d %b %Y %H:%M} IST')
        if trip["demo"]:
            plain.append("Simulation only. No ticket issued or money transferred.")
    msg.set_content("\n".join([*plain, link]))
    attach = bool(trip and trip["legs"] and job.kind == Event.BOOKING_CREATED and not job.context.get("admin"))
    msg.add_alternative(templates.get_template("journey.html").render(
        title=title, text=text, trip=trip, action=action, link=link, attach=attach,
        support_email=os.getenv("SUPPORT_EMAIL") or "support@skyjet.example"), subtype="html")
    if attach:
        msg.add_attachment(calendar_file(job.booking_id, trip), maintype="text", subtype="calendar",
                           filename="SkyJet-trip.ics", params={"method": "PUBLISH", "charset": "utf-8"})
    return msg


def send_message(message):
    mode = os.getenv("SKYJET_MAIL_MODE", "off")
    if mode == "mailpit":
        # This mode never reads an external SMTP hostname or credentials.
        with smtplib.SMTP("mailpit", 1025, timeout=8) as smtp:
            smtp.send_message(message)
    elif mode == "smtp" and os.getenv("ENVIRONMENT") == "production":
        with smtplib.SMTP(os.environ["MAIL_SERVER"], int(os.environ["MAIL_PORT"]), timeout=10) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(os.environ["MAIL_USERNAME"], os.environ["MAIL_PASSWORD"])
            smtp.send_message(message)
    else:
        raise RuntimeError("Email delivery is disabled")
