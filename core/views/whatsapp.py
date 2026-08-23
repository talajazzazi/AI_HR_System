"""
Twilio WhatsApp webhook  (core/views/whatsapp.py)

This is the HTTP layer. Twilio sends an HTTP POST to this view every time
someone messages our WhatsApp number. Our job is simple:

    1. Read the message text out of the request.
    2. Ask WhatsAppService to understand it.
    3. Reply.

There are two ways we reply:

    * FAST commands (help, get, and error messages) finish almost instantly, so
      we answer right away inside the HTTP response using "TwiML" — Twilio's
      little XML format for replies.

    * The SLOW command ("run") calls the AI agents and can take longer than
      Twilio's ~15 second limit for a webhook response. If we wait that long,
      Twilio gives up. So instead we answer "started…" immediately, then finish
      the real work in a background thread and send the final answer with
      Twilio's REST API.

Set up in the Twilio console: point the WhatsApp sender's
"When a message comes in" webhook at:

    POST  https://<your-host>/api/whatsapp/webhook/

NOTE (security): a production app should verify Twilio's request signature so
that only Twilio can call this endpoint. We skip that here to keep the example
simple. See Twilio's "Validating requests" docs when you go live.
"""
import logging
import threading

from django.db import close_old_connections
from django.http import HttpResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

from core.services.whatsapp import WhatsAppService, split_message

logger = logging.getLogger(__name__)


def build_twiml_reply(text: str) -> HttpResponse:
    """
    Wrap our reply text in the XML (TwiML) format Twilio expects.

    Long replies are split into several <Message> blocks so we never send one
    message that is too long for WhatsApp.
    """
    from twilio.twiml.messaging_response import MessagingResponse

    response = MessagingResponse()
    for piece in split_message(text):
        response.message(piece)
    return HttpResponse(str(response), content_type="application/xml")


def run_pipeline_in_background(to_number: str, parsed) -> None:
    """
    Do the slow AI work in a separate thread, then send the answer via REST.

    Because this runs OUTSIDE Django's normal request cycle, we open and close
    the database connections ourselves with close_old_connections().
    """
    close_old_connections()
    try:
        reply_text = WhatsAppService.handle(parsed)      # runs the AI agents
        WhatsAppService.send(to_number, reply_text)      # sends the result back
    except Exception:  # noqa: BLE001
        logger.exception("Background WhatsApp job failed")
        WhatsAppService.send(
            to_number,
            "⚠️ Sorry, the screening job failed. Please try again.",
        )
    finally:
        close_old_connections()


# csrf_exempt: Twilio can't send Django's CSRF token, so we turn that check off
# for this webhook endpoint only.
@method_decorator(csrf_exempt, name="dispatch")
class TwilioWhatsAppWebhookView(View):
    """Handles WhatsApp messages from Twilio at /api/whatsapp/webhook/."""

    def get(self, request, *args, **kwargs):
        # A plain GET lets you open the URL in a browser to confirm it's wired up.
        return HttpResponse("WhatsApp webhook is live. Set this URL in Twilio.")

    def post(self, request, *args, **kwargs):
        # 1. Read what the user sent, and which number it came from.
        message_text = request.POST.get("Body", "")
        from_number = request.POST.get("From", "")

        # 2. Understand the message.
        parsed = WhatsAppService.parse(message_text)

        # 3. SLOW command ("run"): only go async if Twilio creds are configured
        #    (so we can actually send the reply later) and we know who to reply to.
        can_reply_later = WhatsAppService.can_send() and from_number
        if WhatsAppService.is_slow(parsed) and can_reply_later:
            # Start the heavy work in the background...
            threading.Thread(
                target=run_pipeline_in_background,
                args=(from_number, parsed),
                daemon=True,
            ).start()
            # ...and reply immediately so Twilio doesn't time out.
            return build_twiml_reply(
                "⏳ Screening started. I'll send the report and interview "
                "questions here in a moment."
            )

        # 4. FAST command (or no Twilio creds set): just answer right away.
        reply_text = WhatsAppService.handle(parsed)
        return build_twiml_reply(reply_text)