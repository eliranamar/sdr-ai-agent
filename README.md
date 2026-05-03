# ComplAI SDR Agent

A standalone Python app that turns the Week 2 Day 2 notebook into a small, GitHub-ready SDR automation project.

The app uses the OpenAI Agents SDK to generate three cold email drafts, pick the best one, hand it off to an email formatting agent, convert it to HTML, and send it with SendGrid.

## What It Does

- Creates three specialized sales agents:
  - professional
  - witty and engaging
  - short and direct
- Uses a Sales Manager agent to choose the strongest draft.
- Hands the winning draft to an Email Manager agent.
- Generates a subject line and HTML email body.
- Sends the final email through SendGrid.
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
```

`SENDER_EMAIL` must be verified in SendGrid.

## Run

```bash
uv run app.py
```

Open the local Gradio URL printed in the terminal, enter a sales outreach request, and click **Generate and Send Email**.

Example prompt:

```text
Send out a cold sales email addressed to Dear CEO from Alice
```

## Architecture

```mermaid
flowchart TD
    UI["Gradio UI"]
    SM["Sales Manager Agent"]
    SA1["Professional Sales Agent"]
    SA2["Engaging Sales Agent"]
    SA3["Busy Sales Agent"]
    EM["Email Manager Agent"]
    SW["Subject Writer Tool"]
    HC["HTML Converter Tool"]
    SG["SendGrid Tool"]

    UI --> SM
    SM --> SA1
    SM --> SA2
    SM --> SA3
    SM --> EM
    EM --> SW
    EM --> HC
    EM --> SG
```

## Tracing

Runs are wrapped in an OpenAI trace named `Automated SDR`.

View traces at:

https://platform.openai.com/traces

## Notes For GitHub

Do not commit your `.env` file. It contains private API keys and is ignored by `.gitignore`.
