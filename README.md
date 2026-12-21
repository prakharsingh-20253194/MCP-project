# AI Job & Internship Application Agent

An AI-powered career assistant that helps students and job seekers discover relevant jobs and internships, analyze their eligibility, prepare applications and interviews, and track the whole process in one place. It uses **Agentic AI**, **LangGraph** and custom **MCP servers** to automate work that is usually done by hand across many platforms.


---

## Table of Contents

- [Features](#features)
- [Tech Stack](#tech-stack)
- [System Architecture](#system-architecture)
- [LangGraph Workflow](#langgraph-workflow)
- [MCP Servers](#mcp-servers)
- [Data Model](#data-model)
- [Project Structure](#project-structure)


---

## Features

| Feature | Description |
|---|---|
| **Job Discovery** | Searches jobs and internships from multiple sources based on skills, qualifications, interests and preferences. |
| **Resume Analysis & Matching** | Parses the resume, compares it with job descriptions, and returns a match score, missing skills and eligibility result. |
| **Application Assistance** | Suggests resume improvements and generates tailored cover letters for a specific job description. |
| **Interview Preparation** | Generates company- and role-specific interview questions, DSA and technical topics, and a personalized study plan. |
| **Application Tracking** | Tracks each job through: `Saved` → `Applied` → `OA Scheduled` → `Interview Scheduled` → `Selected` / `Rejected`. |
| **Email & Calendar Automation** | Detects recruiter emails, extracts interview dates and deadlines, and creates Google Calendar events and reminders. |
| **Model Evaluation** | Measures ranking quality, resume extraction accuracy and eligibility checking accuracy. |

---

## Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3.11+ |
| LLM | Claude API (or any LangChain-supported LLM) |
| Agent framework | LangChain, LangGraph |
| Tool protocol | Model Context Protocol (MCP) with the Python SDK / FastMCP |
| ML / Embeddings | sentence-transformers, scikit-learn |
| Vector store | FAISS or ChromaDB |
| Database | SQLite (development) / PostgreSQL (production) |
| Document parsing | pdfplumber, python-docx, spaCy |
| External APIs | Job APIs (Adzuna, JSearch, RemoteOK), Gmail API, Google Calendar API |
| Backend | FastAPI |
| Frontend | Streamlit (or React) |
| Evaluation | pandas, scikit-learn, LangSmith (optional) |
| DevOps | Git, Docker |

---

## System Architecture

```
┌──────────────────────────────────────────────────────────────┐
│  User Interface        Streamlit / React                     │
├──────────────────────────────────────────────────────────────┤
│  API Layer             FastAPI                               │
├──────────────────────────────────────────────────────────────┤
│  Agent Layer (LangGraph)                                     │
│  Router → Task Nodes → Validation → Human Approval           │
├──────────────────────────────────────────────────────────────┤
│  MCP Layer                                                   │
│  Job Search │ Resume/Docs │ Gmail │ Google Calendar          │
├──────────────────────────────────────────────────────────────┤
│  Data / External                                             │
│  SQL DB │ Vector DB │ Job APIs │ Google APIs                 │
└──────────────────────────────────────────────────────────────┘
```

The UI sends queries to the API, the LangGraph agent decides what to do, and the MCP servers perform the actual work on external services.

---

## LangGraph Workflow

```
User query
    │
 [Router] ──► job_discovery ──────┐
          ──► resume_matching ────┤
          ──► application_assist ─┼──► [Validation] ──pass──► [Human Approval] ──► Execute / Respond
          ──► interview_prep ─────┤          │ fail                  │ reject
          ──► email_calendar ─────┤          └──► retry              └──► revise / cancel
          ──► tracker_update ─────┘
```

- **Router:** classifies the user's intent and sends it to the right node.
- **Validation node:** checks outputs (schema, consistency with the resume/JD, score sanity) and retries on failure.
- **Human-in-the-loop:** the user must approve important actions such as sending emails, creating calendar events or changing application status.
- **Shared state:** `user_profile`, `resume_data`, `job_list`, `match_scores`, `drafts`, `application_status`, `messages`.

---

## MCP Servers

| Server | Example tools |
|---|---|
| `job-search-server` | `search_jobs`, `get_job_details`, `save_job` |
| `resume-doc-server` | `parse_resume`, `extract_skills`, `generate_cover_letter`, `export_docx` / `export_pdf` |
| `gmail-server` | `list_recruiter_emails`, `read_email`, `classify_email` |
| `calendar-server` | `create_event`, `list_events`, `set_reminder` |

MCP tools are connected to LangGraph nodes using `langchain-mcp-adapters`.

---

## Data Model

| Table | Key fields |
|---|---|
| `users` | id, name, email, preferences |
| `resumes` | id, user_id, raw_text, parsed_json, embedding_id |
| `jobs` | id, source, title, company, location, description, requirements, url, posted_date, embedding_id |
| `matches` | id, user_id, job_id, score, matched_skills, missing_skills, eligible |
| `applications` | id, user_id, job_id, status, applied_date, notes, updated_at |
| `status_history` | id, application_id, old_status, new_status, source, timestamp |
| `email_events` | id, gmail_id, application_id, event_type, extracted_datetime |

---

## Project Structure

```
job-agent/
├── app/
│   ├── main.py                # FastAPI entry point
│   ├── agent/
│   │   ├── graph.py           # LangGraph definition
│   │   ├── state.py           # Shared state schema
│   │   └── nodes/             # router, discovery, matching, apply, interview, email, validate
│   ├── matching/              # embeddings, scoring, eligibility rules
│   └── db/                    # models, migrations
├── mcp_servers/
│   ├── job_search_server.py
│   ├── resume_doc_server.py
│   ├── gmail_server.py
│   └── calendar_server.py
├── evaluation/                # datasets, metrics, notebooks
├── ui/                        # Streamlit or React app
├── tests/
├── Dockerfile
├── requirements.txt
├── .env.example
└── README.md



 Implementation Roadmap

- [ ] **Phase 1 – Foundation:** repo setup, DB schema, FastAPI skeleton, resume parser
- [ ] **Phase 2 – Discovery & Matching:** job-search MCP server, embeddings, match scoring
- [ ] **Phase 3 – LangGraph Agent:** router, task nodes, validation node, human-in-the-loop, checkpointing
- [ ] **Phase 4 – Application & Interview Help:** tailored resume tips, cover letters, interview prep
- [ ] **Phase 5 – Tracking, Email & Calendar:** application tracker, Gmail and Calendar MCP servers
- [ ] **Phase 6 – UI, Evaluation & Deployment:** dashboard, evaluation runs, Docker, demo







