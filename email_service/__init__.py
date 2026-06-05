import logging
import threading
from flask import current_app
from flask_mail import Message
from extensions import mail
from database.db import db
from database.models import EmailLog

logger = logging.getLogger(__name__)


def _send_async_email(app, msg, email_type, resume_id, user_id):
    """Worker function to send mail inside separate thread's app context and log the result."""
    with app.app_context():
        log_entry = EmailLog(
            recipient=", ".join(msg.recipients),
            subject=msg.subject,
            email_type=email_type,
            resume_id=resume_id,
            user_id=user_id
        )
        try:
            mail.send(msg)
            log_entry.status = "sent"
            db.session.add(log_entry)
            db.session.commit()
            logger.info("Successfully sent asynchronous email of type '%s' to %s", email_type, msg.recipients)
        except Exception as e:
            log_entry.status = "failed"
            log_entry.error_message = str(e)
            db.session.add(log_entry)
            try:
                db.session.commit()
            except Exception as commit_err:
                db.session.rollback()
                logger.error("Failed to write failed email log to DB: %s", commit_err)
            logger.error("Failed to send asynchronous email of type '%s' to %s: %s", email_type, msg.recipients, e)


def send_email(subject, recipients, html_body, text_body=None, email_type='general', resume_id=None, user_id=None, sync=False):
    """
    Sends an email using Flask-Mail.
    By default, sending is asynchronous (via a background thread).
    If sync is True, it will send synchronously in the current thread.
    """
    if isinstance(recipients, str):
        recipients = [recipients]

    # Clean empty/none recipients
    recipients = [r for r in recipients if r]
    if not recipients:
        logger.warning("Attempted to send email of type '%s' but recipients list was empty.", email_type)
        return False

    app = current_app._get_current_object()
    sender = app.config.get("MAIL_DEFAULT_SENDER", "no-reply@intellihire.ai")

    msg = Message(
        subject=subject,
        recipients=recipients,
        html=html_body,
        body=text_body,
        sender=sender
    )

    if sync or app.config.get("TESTING"):
        # Send synchronously
        log_entry = EmailLog(
            recipient=", ".join(recipients),
            subject=subject,
            email_type=email_type,
            resume_id=resume_id,
            user_id=user_id
        )
        try:
            mail.send(msg)
            log_entry.status = "sent"
            db.session.add(log_entry)
            db.session.commit()
            logger.info("Successfully sent synchronous email of type '%s' to %s", email_type, recipients)
            return True
        except Exception as e:
            log_entry.status = "failed"
            log_entry.error_message = str(e)
            db.session.add(log_entry)
            try:
                db.session.commit()
            except Exception as commit_err:
                db.session.rollback()
                logger.error("Failed to write failed email log to DB: %s", commit_err)
            logger.error("Failed to send synchronous email of type '%s' to %s: %s", email_type, recipients, e)
            return False
    else:
        # Send asynchronously in a background thread
        thread = threading.Thread(
            target=_send_async_email,
            args=(app, msg, email_type, resume_id, user_id)
        )
        thread.start()
        return True
