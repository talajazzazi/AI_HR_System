"""
Twilio WhatsApp webhook.

Twilio sends an HTTP POST to this endpoint whenever a user messages the WhatsApp
number. For fast commands (help, errors, retrieving stored results) we reply
immediately with TwiML. For a slow command (running the AI pipeline) we
acknowledge immediately and push the results with the Twilio REST API from a
background thread, so we don't hit Twilio's ~15 second webhook timeout.

Wire this URL into the Twilio console as the "When a message comes in" webhook
for your WhatsApp sender (or the WhatsApp Sandbox):

    POST  https://<your-host>/api/whatsapp/webhook/
"""
import logging
import threading

from django.conf import settings
from django.db import close_old_connections
from django.http import HttpResponse, HttpResponseForbidden
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

from core.services.whatsapp_service import WhatsAppService

logger = logging.getLogger(__name__)


def _twiml(*messages) -> HttpResponse:
    """Build a TwiML MessagingResponse containing one <Message> per string."""
    from twilio.twiml.messaging_response import MessagingResponse

    resp = MessagingResponse()
    for body in messages:
        resp.message(body)
    return HttpResponse(str(resp), content_type="application/xml")


def _run_in_background(to: str, parsed) -> None:
    """Run the (slow) pipeline in a worker thread and send the reply via REST."""
    close_old_connections()
    try:
        messages = WhatsAppService.handle(parsed)
    except Exception:  # noqa: BLE001
        logger.exception("Background WhatsApp job failed")
        messages = ["⚠️ Sorry, the screening job failed. Please try again."]
    finally:
        close_old_connections()

    try:
        WhatsAppService.send(to, messages)
    except Exception:  # noqa: BLE001
        logger.exception("Failed to send WhatsApp results")


@method_decorator(csrf_exempt, name="dispatch")
class TwilioWhatsAppWebhookView(View):
    """POST /api/whatsapp/webhook/ — Twilio inbound message webhook."""

    def post(self, request, *args, **kwargs):
        if getattr(settings, "TWILIO_VALIDATE_REQUESTS", False):
            if not self._is_valid_twilio_request(request):
                return HttpResponseForbidden("Invalid Twilio signature.")

        body = request.POST.get("Body", "")
        from_number = request.POST.get("From", "")

        parsed = WhatsAppService.parse(body)

        # Slow path: run in the background *only* if we can send the reply later.
        if (
            WhatsAppService.is_slow(parsed)
            and WhatsAppService.can_send()
            and from_number
        ):
            threading.Thread(
                target=_run_in_background,
                args=(from_number, parsed),
                daemon=True,
            ).start()
            return _twiml(
                "⏳ Screening started. I'll send the report and interview "
                "questions here in a moment."
            )

        # Fast path (or no REST creds configured): reply inline via TwiML.
        # Note: running the pipeline inline can exceed Twilio's timeout — see
        # the setup notes. Configure TWILIO_* creds to enable the async path.
        messages = WhatsAppService.handle(parsed)
        return _twiml(*messages)

    def get(self, request, *args, **kwargs):
        # Handy for a quick browser check that the endpoint is wired up.
        return HttpResponse("WhatsApp webhook is live. Configure this URL in Twilio.")

    @staticmethod
    def _is_valid_twilio_request(request) -> bool:
        from twilio.request_validator import RequestValidator

        validator = RequestValidator(settings.TWILIO_AUTH_TOKEN)
        signature = request.headers.get("X-Twilio-Signature", "")
        url = request.build_absolute_uri()
        return validator.validate(url, request.POST.dict(), signature)