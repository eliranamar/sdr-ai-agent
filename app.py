import os
from typing import Dict

import gradio as gr
import sendgrid
from agents import Agent, Runner, function_tool, trace
from dotenv import load_dotenv
from sendgrid.helpers.mail import Content, Email, Mail, To


load_dotenv(override=True)

MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")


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
def send_html_email(subject: str, html_body: str) -> Dict[str, str]:
    """Send out an email with the given subject and HTML body to the configured recipient."""
    sg = sendgrid.SendGridAPIClient(api_key=os.environ["SENDGRID_API_KEY"])
    from_email = Email(os.environ["SENDER_EMAIL"])
    to_email = To(os.environ["RECIPIENT_EMAIL"])
    content = Content("text/html", html_body)
    mail = Mail(from_email, to_email, subject, content).get()
    response = sg.client.mail.send.post(request_body=mail)
    return {"status": "success", "sendgrid_status_code": str(response.status_code)}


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


async def run_sdr_workflow(message: str):
    missing_vars = required_environment()
    if missing_vars:
        yield "Missing required environment variables:\n\n" + "\n".join(
            f"- {var}" for var in missing_vars
        )
        return

    if not message.strip():
        yield "Please enter a sales outreach request."
        return

    yield "Generating three drafts, selecting the best email, formatting it, and sending it..."

    try:
        with trace("Automated SDR"):
            result = await Runner.run(SALES_MANAGER, message.strip())
    except Exception as exc:
        yield f"Workflow failed:\n\n{exc}"
        return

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


if __name__ == "__main__":
    build_ui().launch()
