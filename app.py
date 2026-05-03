import logging
import os
from email.utils import parseaddr
from typing import Any, Dict

import gradio as gr
import sendgrid
import uvicorn
from agents import Agent, Runner, function_tool, trace
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from sendgrid.helpers.mail import Content, Email, Mail, To
from starlette.datastructures import UploadFile


load_dotenv(override=True)

MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

logging.basicConfig(
    level=LOG_LEVEL,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger("sdr_agent")


def required_environment() -> list[str]:
    """Return missing env vars needed to run the SDR workflow."""
    required_vars = [
        "OPENAI_API_KEY",
        "SENDGRID_API_KEY",
        "SENDER_EMAIL",
        "RECIPIENT_EMAIL",
    ]
    return [var for var in required_vars if not os.getenv(var)]


@function_tool
def send_html_email(
    subject: str, html_body: str, recipient_email: str | None = None
) -> Dict[str, str]:
    """Send out an email with the given subject and HTML body."""
    recipient = recipient_email or os.environ["RECIPIENT_EMAIL"]
    logger.info("Sending email to %s with subject %r", recipient, subject)
    sg = sendgrid.SendGridAPIClient(api_key=os.environ["SENDGRID_API_KEY"])
    from_email = Email(os.environ["SENDER_EMAIL"])
    to_email = To(recipient)
    content = Content("text/html", html_body)
    mail = Mail(from_email, to_email, subject, content).get()
    response = sg.client.mail.send.post(request_body=mail)
    logger.info("SendGrid accepted email with status %s", response.status_code)
    return {"status": "success", "sendgrid_status_code": str(response.status_code)}


def build_email_response_agent() -> Agent:
    subject_writer = Agent(
        name="Reply subject writer",
        instructions=(
            "You write concise email reply subjects. Preserve the original subject "
            "when possible and add Re: if it is not already present."
        ),
        model=MODEL,
    )
    html_converter = Agent(
        name="Reply HTML email body converter",
        instructions=(
            "You convert plain text email replies to clean, professional HTML. Keep "
            "the layout simple and readable."
        ),
        model=MODEL,
    )

    return Agent(
        name="Email Response Agent",
        instructions=(
            "You handle replies to ComplAI sales outreach. You receive a parsed "
            "SendGrid Inbound Parse webhook payload with sender, recipient, subject, "
            "text, html, and sender_email fields.\n\n"
            "Your job is to decide the best next response and send it using the "
            "available tools. If the sender is interested, send a helpful reply that "
            "suggests a short discovery call. If they raise an objection, answer it "
            "briefly and keep the conversation open. If they ask to unsubscribe, do "
            "not send an email; simply state that no reply should be sent.\n\n"
            "When sending a reply, first use subject_writer, then html_converter, "
            "then send_html_email. Pass sender_email as recipient_email "
            "to send_html_email."
        ),
        tools=[
            subject_writer.as_tool(
                tool_name="subject_writer",
                tool_description="Write a subject for a reply email",
            ),
            html_converter.as_tool(
                tool_name="html_converter",
                tool_description="Convert a reply email body to HTML",
            ),
            send_html_email,
        ],
        model=MODEL,
    )


def build_sales_manager() -> Agent:
    professional_instructions = (
        "You are a sales agent working for ComplAI, a company that provides a SaaS "
        "tool for ensuring SOC2 compliance and preparing for audits, powered by AI. "
        "You write professional, serious cold emails."
    )

    engaging_instructions = (
        "You are a humorous, engaging sales agent working for ComplAI, a company "
        "that provides a SaaS tool for ensuring SOC2 compliance and preparing for "
        "audits, powered by AI. You write witty, engaging cold emails that are likely "
        "to get a response."
    )

    concise_instructions = (
        "You are a busy sales agent working for ComplAI, a company that provides a "
        "SaaS tool for ensuring SOC2 compliance and preparing for audits, powered by "
        "AI. You write concise, to the point cold emails."
    )

    sales_agent1 = Agent(
        name="Professional Sales Agent",
        instructions=professional_instructions,
        model=MODEL,
    )
    sales_agent2 = Agent(
        name="Engaging Sales Agent",
        instructions=engaging_instructions,
        model=MODEL,
    )
    sales_agent3 = Agent(
        name="Busy Sales Agent",
        instructions=concise_instructions,
        model=MODEL,
    )

    subject_writer = Agent(
        name="Email subject writer",
        instructions=(
            "You can write a subject for a cold sales email. You are given a message "
            "and you need to write a subject for an email that is likely to get a response."
        ),
        model=MODEL,
    )
    html_converter = Agent(
        name="HTML email body converter",
        instructions=(
            "You can convert a text email body to an HTML email body. You are given a "
            "text email body which might have some markdown and you need to convert it "
            "to an HTML email body with simple, clear, compelling layout and design."
        ),
        model=MODEL,
    )

    emailer_agent = Agent(
        name="Email Manager",
        instructions=(
            "You are an email formatter and sender. You receive the body of an email "
            "to be sent. First use the subject_writer tool to write a subject for the "
            "email, then use the html_converter tool to convert the body to HTML. "
            "Finally, use the send_html_email tool to send the email with the subject "
            "and HTML body."
        ),
        tools=[
            subject_writer.as_tool(
                tool_name="subject_writer",
                tool_description="Write a subject for a cold sales email",
            ),
            html_converter.as_tool(
                tool_name="html_converter",
                tool_description="Convert a text email body to an HTML email body",
            ),
            send_html_email,
        ],
        model=MODEL,
        handoff_description="Convert an email to HTML and send it",
    )

    sales_tools = [
        sales_agent1.as_tool(
            tool_name="sales_agent1",
            tool_description="Write a cold sales email",
        ),
        sales_agent2.as_tool(
            tool_name="sales_agent2",
            tool_description="Write a cold sales email",
        ),
        sales_agent3.as_tool(
            tool_name="sales_agent3",
            tool_description="Write a cold sales email",
        ),
    ]

    sales_manager_instructions = """
You are a Sales Manager at ComplAI. Your goal is to find the single best cold sales email using the sales_agent tools.

Follow these steps carefully:
1. Generate Drafts: Use all three sales_agent tools to generate three different email drafts. Do not proceed until all three drafts are ready.

2. Evaluate and Select: Review the drafts and choose the single best email using your judgment of which one is most effective.
You can use the tools multiple times if you're not satisfied with the results from the first try.

3. Handoff for Sending: Pass ONLY the winning email draft to the 'Email Manager' agent. The Email Manager will take care of formatting and sending.

Crucial Rules:
- You must use the sales agent tools to generate the drafts - do not write them yourself.
- You must hand off exactly ONE email to the Email Manager - never more than one.
"""

    return Agent(
        name="Sales Manager",
        instructions=sales_manager_instructions,
        tools=sales_tools,
        handoffs=[emailer_agent],
        model=MODEL,
    )


SALES_MANAGER = build_sales_manager()
EMAIL_RESPONSE_AGENT = build_email_response_agent()


def required_webhook_environment() -> list[str]:
    """Return missing env vars needed to handle inbound reply webhooks."""
    required_vars = [
        "OPENAI_API_KEY",
        "SENDGRID_API_KEY",
        "SENDER_EMAIL",
    ]
    return [var for var in required_vars if not os.getenv(var)]


def verify_webhook_request(request: Request) -> None:
    expected_token = os.getenv("SENDGRID_WEBHOOK_TOKEN")
    if not expected_token:
        logger.debug("Webhook token verification skipped; SENDGRID_WEBHOOK_TOKEN is unset")
        return

    provided_token = request.headers.get("x-webhook-token") or request.query_params.get(
        "token"
    )
    if provided_token != expected_token:
        logger.warning("Rejected SendGrid webhook request with invalid token")
        raise HTTPException(status_code=401, detail="Invalid webhook token")
    logger.debug("SendGrid webhook token verified")


async def parse_sendgrid_payload(request: Request) -> Dict[str, Any]:
    content_type = request.headers.get("content-type", "")
    logger.info("Parsing SendGrid webhook payload with content type %r", content_type)
    if "application/json" in content_type:
        payload = dict(await request.json())
        logger.debug("Parsed JSON webhook payload keys: %s", sorted(payload.keys()))
        return payload

    form = await request.form()
    payload: Dict[str, Any] = {}
    for key, value in form.multi_items():
        if isinstance(value, UploadFile):
            payload.setdefault("attachments", []).append(value.filename)
        else:
            payload[key] = value
    logger.debug("Parsed form webhook payload keys: %s", sorted(payload.keys()))
    if payload.get("attachments"):
        logger.info("Webhook included attachments: %s", payload["attachments"])
    return payload


def format_reply_payload(payload: Dict[str, Any]) -> str:
    fields = [
        "from",
        "to",
        "subject",
        "text",
        "html",
        "sender_email",
        "envelope",
        "headers",
    ]
    return "\n\n".join(
        f"{field}: {payload.get(field, '')}" for field in fields if payload.get(field)
    )


async def handle_email_reply(payload: Dict[str, Any]) -> str:
    sender = payload.get("from")
    if not sender:
        logger.warning("SendGrid webhook payload missing required 'from' field")
        raise HTTPException(status_code=400, detail="SendGrid payload is missing 'from'")

    payload["sender_email"] = parseaddr(str(sender))[1] or str(sender)
    logger.info(
        "Handling reply from %s with subject %r",
        payload["sender_email"],
        payload.get("subject", ""),
    )

    missing_vars = required_webhook_environment()
    if missing_vars:
        logger.error("Cannot handle reply; missing environment variables: %s", missing_vars)
        raise HTTPException(
            status_code=500,
            detail=f"Missing required environment variables: {', '.join(missing_vars)}",
        )

    with trace("SendGrid Reply Webhook"):
        result = await Runner.run(EMAIL_RESPONSE_AGENT, format_reply_payload(payload))
    logger.info("Email Response Agent completed for %s", payload["sender_email"])
    return str(result.final_output)


async def run_sdr_workflow(message: str):
    missing_vars = required_environment()
    if missing_vars:
        logger.warning("Cannot run SDR workflow; missing environment variables: %s", missing_vars)
        yield "Missing required environment variables:\n\n" + "\n".join(
            f"- {var}" for var in missing_vars
        )
        return

    if not message.strip():
        logger.info("SDR workflow skipped because the request was blank")
        yield "Please enter a sales outreach request."
        return

    logger.info("Starting SDR workflow for request length %d", len(message.strip()))
    yield "Generating three drafts, selecting the best email, formatting it, and sending it..."

    try:
        with trace("Automated SDR"):
            result = await Runner.run(SALES_MANAGER, message.strip())
    except Exception as exc:
        logger.exception("SDR workflow failed")
        yield f"Workflow failed:\n\n{exc}"
        return

    logger.info("SDR workflow completed and sent to %s", os.environ["RECIPIENT_EMAIL"])
    yield (
        "Email workflow complete.\n\n"
        f"Sent to: {os.environ['RECIPIENT_EMAIL']}\n\n"
        f"Agent result:\n{result.final_output}"
    )


def build_ui() -> gr.Blocks:
    with gr.Blocks(title="ComplAI SDR Agent") as demo:
        gr.Markdown(
            """
# ComplAI SDR Agent

Generate, select, format, and send a cold sales email using OpenAI Agents and SendGrid.
"""
        )

        message = gr.Textbox(
            label="Sales outreach request",
            value="Send out a cold sales email addressed to Dear CEO from Alice",
            lines=3,
        )
        output = gr.Textbox(label="Run status", lines=12)
        run_button = gr.Button("Generate and Send Email", variant="primary")

        run_button.click(
            fn=run_sdr_workflow,
            inputs=message,
            outputs=output,
        )

    return demo


async def sendgrid_reply_webhook(request: Request) -> Dict[str, str]:
    logger.info("Received SendGrid reply webhook")
    verify_webhook_request(request)
    payload = await parse_sendgrid_payload(request)
    agent_result = await handle_email_reply(payload)
    logger.info("SendGrid reply webhook processed successfully")
    return {"status": "processed", "agent_result": agent_result}


def build_app() -> FastAPI:
    logger.info("Building ComplAI SDR app with model %s", MODEL)
    app = FastAPI(title="ComplAI SDR Agent")
    app.add_api_route(
        "/webhooks/sendgrid/reply",
        sendgrid_reply_webhook,
        methods=["POST"],
    )

    return gr.mount_gradio_app(app, build_ui(), path="/")


if __name__ == "__main__":
    logger.info("Starting server on port %s", os.getenv("PORT", "7860"))
    uvicorn.run(build_app(), host="0.0.0.0", port=int(os.getenv("PORT", "7860")))
