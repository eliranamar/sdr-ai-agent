# ComplAI SDR Agent

A standalone Python app that turns the Week 2 Day 2 notebook into a small, GitHub-ready SDR automation project.

The app uses the OpenAI Agents SDK to generate three cold email drafts, pick the best one, hand it off to an email formatting agent, convert it to HTML, and send it with SendGrid.
It also exposes a SendGrid Inbound Parse webhook that lets an agent respond to prospect replies.

## What It Does

- Creates three specialized sales agents:
  - professional
  - witty and engaging
  - short and direct
- Uses a Sales Manager agent to choose the strongest draft.
- Hands the winning draft to an Email Manager agent.
- Generates a subject line and HTML email body.
- Sends the final email through SendGrid.
- Handles inbound SendGrid reply webhooks.
- Uses an Email Response Agent to decide whether and how to answer a reply.
- Provides a simple Gradio web UI.

## Requirements

- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- OpenAI API key
- SendGrid API key
- A verified SendGrid sender email address

## Setup

Install dependencies (uv creates and manages the virtual environment automatically):

```bash
uv sync
```

Create your local environment file:

```bash
cp .env.example .env
```

Fill in `.env`:

```bash
OPENAI_API_KEY=your-openai-api-key
SENDGRID_API_KEY=your-sendgrid-api-key
SENDER_EMAIL=your-verified-sendgrid-sender@example.com
RECIPIENT_EMAIL=prospect@example.com
OPENAI_MODEL=gpt-4o-mini
LOG_LEVEL=INFO
SENDGRID_WEBHOOK_TOKEN=change-me
```

`SENDER_EMAIL` must be verified in SendGrid.
`LOG_LEVEL` is optional and defaults to `INFO`. Use `DEBUG` for more webhook parsing detail.
`SENDGRID_WEBHOOK_TOKEN` is optional. If set, webhook requests must include it as either an `x-webhook-token` header or `token` query parameter.

## Run

```bash
uv run app.py
```

Open the local Gradio URL printed in the terminal, enter a sales outreach request, and click **Generate and Send Email**.

Example prompt:

```text
Send out a cold sales email addressed to Dear CEO from Alice
```

## SendGrid Reply Webhook

The app exposes this endpoint for SendGrid Inbound Parse:

```text
POST /webhooks/sendgrid/reply
```

For local testing, expose the app with a tunnel such as ngrok:

```bash
ngrok http 7860
```

Then configure SendGrid Inbound Parse to post replies to:

```text
https://your-tunnel-url/webhooks/sendgrid/reply?token=change-me
```

The webhook accepts SendGrid form posts and forwards the parsed reply to the Email Response Agent. The agent can use the existing subject writer, HTML converter, and SendGrid email tool to reply to the original sender.

## Architecture

```mermaid
flowchart TD
    UI["Gradio UI"]
    SM["Sales Manager Agent"]
    SA1["Professional Sales Agent"]
    SA2["Engaging Sales Agent"]
    SA3["Busy Sales Agent"]
    EM["Email Manager Agent"]
    RA["Email Response Agent"]
    SW["Subject Writer Tool"]
    HC["HTML Converter Tool"]
    SG["SendGrid Tool"]
    WH["SendGrid Reply Webhook"]

    UI --> SM
    SM --> SA1
    SM --> SA2
    SM --> SA3
    SM --> EM
    EM --> SW
    EM --> HC
    EM --> SG
    WH --> RA
    RA --> SW
    RA --> HC
    RA --> SG
```

## Tracing

Runs are wrapped in an OpenAI trace named `Automated SDR`.

View traces at:

https://platform.openai.com/traces

## Notes For GitHub

Do not commit your `.env` file. It contains private API keys and is ignored by `.gitignore`.
