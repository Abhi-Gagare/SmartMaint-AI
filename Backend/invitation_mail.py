"""Best-effort welcome email after an organization invitation is accepted."""
import logging
from email_templates import employee_welcome_email

logger = logging.getLogger(__name__)


def send_employee_welcome(email: str, full_name: str, organization: str, role: str) -> bool:
    from main import send_email, settings
    try:
        text, html = employee_welcome_email(full_name, organization, role, settings.frontend_origin)
        send_email(email, 'Welcome to your SmartMaint AI workspace', text, html)
        return True
    except Exception:
        logger.exception('Could not send employee welcome email')
        return False
