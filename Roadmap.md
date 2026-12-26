# OpsPilot – Final Development Roadmap

**Product:** OpsPilot  
**Tagline:** Investigate. Understand. Resolve. Verify.  
**Domain:** Agentic AI | Generative AI | IT Operations | Intelligent Automation

---

# 1. Project Vision

Build OpsPilot, an Agentic AI-powered IT Operations assistant that investigates application and infrastructure incidents, identifies probable root causes using operational evidence, recommends safe corrective actions, obtains human approval, executes approved remediation in a controlled test environment, and verifies whether the issue has been resolved.

OpsPilot should behave like an intelligent IT operations engineer—not simply a chatbot that answers questions.

The system should:
- Understand incidents described in natural language.
- Dynamically plan investigations.
- Collect and correlate logs, metrics, database diagnostics, and historical incident information.
- Identify probable root causes with supporting evidence.
- Explain confidence, alternatives, and missing evidence.
- Recommend corrective actions.
- Require explicit human approval before remediation.
- Execute only predefined, allowlisted remediation actions.
- Verify the outcome after remediation.
- Maintain a complete audit trail.
- Generate incident reports and operational analytics.

**Core principle:** Build a reliable, evidence-driven incident investigation and resolution system. Do not prioritize visual polish over working functionality.

# 2. Technology Stack

Use the following stack unless a technical limitation requires a documented change.

### Backend
- Python
- FastAPI
- Pydantic
- SQLAlchemy
- SQLite initially for OpsPilot metadata, with a clean path to PostgreSQL.

### AI and Agent Orchestration
- Groq API for LLM inference.
- LangGraph for agent orchestration.
- LangChain Groq integration or the official Groq SDK.
- Keep the LLM provider configurable through environment variables.
- Never hardcode API keys or model names throughout the codebase.

### Knowledge Retrieval
- Sentence Transformers for embeddings.
- ChromaDB as the vector database.
- Retrieval-Augmented Generation (RAG) for runbooks and historical incidents.

### Frontend
- Streamlit.
- Plotly for charts and analytics.
- Pandas for data processing.

### Operational Environment
- Docker and Docker Compose.
- A small FastAPI-based Payment Service.
- Real PostgreSQL database.
- Prometheus for metrics collection.
- OpsPilot FastAPI backend.
- Streamlit frontend.

Grafana may be added later if useful.

### Testing and Quality
- Pytest.
- API and integration tests.
- Docker-based end-to-end tests.
- Structured logging.
- Environment-based configuration.

**Do not train or fine-tune an AI model.** Use Groq inference, retrieval, structured prompts, and orchestration.

# 3. Core Engineering Principles

Follow these principles throughout development:

1. Build one complete working incident-to-remediation flow before expanding into many scenarios.
2. Use real services, real PostgreSQL, actual logs, and collected metrics in the primary demonstration.
3. Use deterministic Python for tasks that do not require AI judgment.
4. Use LangGraph nodes for specialized AI agents.
5. Keep agents focused and avoid unnecessary LLM calls.
6. Summarize large logs before sending relevant information to Groq.
7. Apply timeouts, token limits, retry limits, and maximum investigation-step limits.
8. Keep the ground-truth answers inaccessible to the agents.
9. Require explicit human approval for every remediation.
10. Never claim an incident is resolved without verification evidence.
11. Keep the architecture modular, maintainable, testable, and extensible.
12. Do not fabricate metrics, test results, evaluation scores, or operational evidence.

# 4. Final Development Roadmap

Execute the following phases in order.

## PHASE 1 – Project Foundation and Architecture

**Objective:** Establish a clean, maintainable project foundation.

Tasks:
- Inspect the existing workspace before making changes.
- Create the project directory structure.
- Set up the Python environment and dependencies.
- Configure FastAPI.
- Configure Streamlit.
- Configure Docker and Docker Compose.
- Set up environment variables and `.env.example`.
- Configure Groq integration without exposing API keys.
- Create database models and initial migrations or schema setup.
- Establish structured logging.
- Add health-check endpoints.
- Create initial tests.

Create these documentation files:
- `PROJECT_PLAN.md`
- `ARCHITECTURE.md`
- `IMPLEMENTATION_CHECKLIST.md`
- `API_DOCUMENTATION.md`
- `SECURITY.md`

**Deliverable:** A working project foundation with services starting successfully and basic tests passing.

## PHASE 2 – Build the Real Test Environment

**Objective:** Create a small operational environment that OpsPilot can investigate.

Use Docker Compose to run:

1. Payment Service – FastAPI application.
2. PostgreSQL – real database.
3. Prometheus – metrics collection.
4. OpsPilot Backend – FastAPI.
5. OpsPilot Frontend – Streamlit.

Implement the Payment Service with:
- Basic payment API endpoints.
- PostgreSQL connectivity.
- Database connection pooling.
- Structured application logs.
- Health-check endpoints.
- Prometheus metrics instrumentation.
- A controlled test-only fault injection mechanism.

Implement initial fault scenarios, beginning with database connection pool exhaustion.

The environment must generate genuine operational evidence. Do not replace the primary demonstration with hardcoded sample logs or invented metrics.

**Deliverable:** A working Docker-based environment where the Payment Service interacts with a real PostgreSQL database and produces observable logs and metrics.

## PHASE 3 – Diagnostic Tools and Operational Data Collection

**Objective:** Give OpsPilot reliable tools to investigate the environment.

Implement deterministic Python tools for:

- Application log collection.
- Log parsing and filtering.
- Error grouping and frequency analysis.
- Timestamp and event extraction.
- Prometheus metric collection.
- CPU and memory metrics where instrumented.
- Request latency and error-rate analysis.
- Database connection statistics.
- Database connection pool utilization.
- Active connection inspection.
- Database health checks.
- Service availability checks.
- Recent incident retrieval.

Each diagnostic tool should return structured, validated data.

Include:
- Tool execution status.
- Timestamps.
- Source identifiers.
- Error handling.
- Timeouts.
- Evidence references.

**Deliverable:** Tested diagnostic tools capable of collecting real operational evidence from the test environment.

## PHASE 4 – First Complete End-to-End Incident Workflow

**Objective:** Complete one fully functional incident investigation before building the entire agent ecosystem.

The first scenario must be:

**Database Connection Pool Exhaustion in the Payment Service.**

Implement the complete workflow:

1. Trigger the controlled fault.
2. Generate a real incident through the OpsPilot interface or API.
3. Assign a unique incident ID.
4. Capture the incident description.
5. Collect application logs.
6. Inspect PostgreSQL and connection pool health.
7. Collect relevant service metrics.
8. Correlate the collected evidence.
9. Identify the probable root cause.
10. Present supporting evidence and confidence.
11. Generate a remediation recommendation.
12. Display the recommendation for human approval.
13. Execute the approved action through a secure service admin endpoint.
14. Recheck database and application health.
15. Verify whether the fault has been resolved.
16. Update the incident status.
17. Record the full investigation and remediation history.

At this stage, use a simple but functional investigation workflow. Do not wait for the complete multi-agent architecture or polished dashboard.

**Deliverable:** A working end-to-end incident-to-remediation pipeline with real evidence, approval, execution, verification, and audit records.

## PHASE 5 – Groq and LangGraph Multi-Agent Architecture

**Objective:** Convert the initial workflow into a modular agentic system.

Implement the following agents as LangGraph nodes.

### 1. Incident Understanding Agent
- Understand natural-language incident descriptions.
- Extract affected systems and symptoms.
- Classify incident category and severity.
- Produce structured incident context.

### 2. Orchestrator Agent
- Create investigation plans.
- Select appropriate diagnostic agents and tools.
- Maintain shared investigation state.
- Support conditional execution.
- Handle failures and retries.
- Enforce investigation limits.

### 3. Log Analysis Agent
- Analyze structured log summaries.
- Identify errors and recurring patterns.
- Detect unusual events.
- Return evidence-backed findings.

### 4. Monitoring Agent
- Analyze relevant infrastructure and application metrics.
- Identify abnormal resource utilization.
- Detect latency and availability problems.
- Correlate metric anomalies with incident events.

### 5. Database Diagnostic Agent
- Inspect database health.
- Analyze connection pool utilization.
- Detect connection exhaustion and timeouts.
- Identify database-related anomalies.

### 6. Knowledge Retrieval Agent
- Retrieve relevant runbooks.
- Search historical incident information.
- Return relevant source references.
- Explain how retrieved information supports the investigation.

### 7. Historical Incident Agent
- Find similar previous incidents.
- Compare symptoms and evidence.
- Identify previously successful resolutions.
- Avoid assuming similar symptoms always mean identical causes.

### 8. Root Cause Analysis Agent
- Correlate findings from multiple agents.
- Identify the most probable cause.
- Present alternative explanations.
- Highlight missing evidence.
- Provide a calibrated confidence estimate.
- Never invent supporting evidence.

### 9. Remediation Planning Agent
- Recommend predefined corrective actions.
- Explain expected outcomes.
- Identify risks and prerequisites.
- Provide rollback considerations.
- Never execute remediation directly.

### 10. Audit Module
- Record incident events and investigation steps.
- Record tool execution and approval events.
- Record remediation outcomes.
- Maintain timestamps and traceability.

**Important:** Audit logging, state transitions, approval validation, metric calculations, database queries, and other deterministic operations must use normal Python code—not an LLM.

**Deliverable:** A modular LangGraph workflow with clearly defined state, agent inputs and outputs, tool permissions, and error handling.

## PHASE 6 – Secure Remediation and Human Approval

**Objective:** Implement controlled, auditable remediation.

Remediation must happen only through authenticated, predefined, allowlisted administrative endpoints exposed by the test services.

Never use:
- Docker socket access.
- Arbitrary shell execution.
- Unrestricted command execution.
- Unrestricted SQL execution.
- Arbitrary code execution.

Implement:

- Remediation action registry.
- Allowlisted action definitions.
- Strict parameter validation.
- Test-environment target validation.
- Authenticated administrative endpoints.
- Human approval workflow.
- Approval tied to the exact action, parameters, target environment, and action version.
- Duplicate execution prevention.
- Idempotency where possible.
- Execution timeouts.
- Failure handling.
- Rollback or recovery guidance.
- Post-remediation verification.

The human must explicitly approve an action before execution.

The production environment must not be a remediation target. Enforce this through backend configuration and authorization, not just frontend restrictions.

**Deliverable:** A secure approval-to-execution-to-verification workflow.

## PHASE 7 – Incident Management and Audit Trail

**Objective:** Make incident handling traceable and manageable.

Implement:

- Unique incident IDs.
- Incident creation.
- Incident classification.
- Severity and priority.
- Incident status tracking.
- Investigation history.
- Evidence storage and references.
- Agent activity history.
- Tool execution history.
- Human approval records.
- Remediation records.
- Verification results.
- Incident search and filtering.
- Timeline view.
- PDF incident reports.

Suggested incident lifecycle:

`NEW → INVESTIGATING → ROOT_CAUSE_IDENTIFIED → AWAITING_APPROVAL → REMEDIATING → VERIFYING → RESOLVED`

Also support:
- FAILED
- REQUIRES_HUMAN_REVIEW
- INSUFFICIENT_EVIDENCE

All important state transitions must be validated and recorded by deterministic backend logic.

**Deliverable:** A complete incident management and audit system.

## PHASE 8 – Knowledge Base and RAG

**Objective:** Give OpsPilot access to operational knowledge.

Create an initial knowledge base containing:

- 10–15 operational runbooks.
- 10–15 historical incident records.
- Troubleshooting procedures.
- Service architecture documentation.
- Database troubleshooting guidance.
- Common application failure patterns.
- Remediation procedures.

Use:
- Sentence Transformers for embeddings.
- ChromaDB for vector storage.
- Retrieval-Augmented Generation for knowledge access.

Requirements:
- Chunk and index documents.
- Retrieve relevant passages.
- Preserve document references and metadata.
- Display supporting sources in investigation results.
- Avoid unsupported conclusions when retrieval results are weak.
- Include historical incidents with similar symptoms but different true causes.

**Ground-truth isolation requirement:**

Store the actual fault cause for evaluation in a separate evaluation dataset. The agents and production application must never be able to retrieve this ground truth.

Only the evaluation harness may access it.

**Deliverable:** A functioning RAG knowledge base with traceable retrieval and evidence references.

## PHASE 9 – Expand Incident Scenarios

**Objective:** Demonstrate that OpsPilot can investigate multiple types of operational problems.

After the first scenario works reliably, add scenarios such as:

1. Database connection pool exhaustion.
2. Database query timeout.
3. High database connection usage.
4. Payment API high latency.
5. Increased HTTP 5xx errors.
6. CPU utilization spike.
7. Memory pressure.
8. Disk space exhaustion.
9. Service dependency unavailable.
10. Database unavailable.
11. Increased request failure rate.
12. Application configuration problem.

Each scenario should have:
- A controlled fault injection method.
- Observable logs and metrics.
- A known ground-truth cause stored separately.
- Expected diagnostic evidence.
- Expected remediation options, if safe and supported.
- Verification criteria.

Include misleading scenarios where multiple faults produce similar symptoms.

**Deliverable:** A growing collection of reproducible, testable operational incidents.

## PHASE 10 – Evaluation and Benchmarking

**Objective:** Measure whether OpsPilot provides real value compared with a simpler LLM-based approach.

Build an evaluation harness that compares:

1. Plain LLM baseline.
2. OpsPilot agentic investigation workflow.

Give both approaches comparable initial incident information and access to equivalent evidence and tools where applicable.

Evaluate:
- Root cause identification accuracy.
- Evidence relevance.
- Correct use of diagnostic tools.
- Investigation completion time.
- Token consumption.
- Number of LLM calls.
- Number of tool calls.
- Remediation success rate.
- Verification success rate.
- Safety violations.
- Ability to recognize insufficient evidence.

Test:
- Known fault scenarios.
- Misleading scenarios.
- Unseen fault scenarios.
- Multiple interacting faults.
- Insufficient-evidence scenarios.

The evaluator must use the isolated ground-truth dataset.

Do not hardcode benchmark results or fabricate performance improvements. Display actual measured results.

**Deliverable:** Reproducible evaluation reports and a comparison dashboard.

## PHASE 11 – Professional Streamlit Dashboard

**Objective:** Create a polished and usable interface around the working system.

Build these pages:

### 1. Overview Dashboard
- Total incidents.
- Open incidents.
- Resolved incidents.
- Critical incidents.
- Recent activity.
- Incident trends.
- Service health indicators.

### 2. Incident Management
- Create incident.
- View incident details.
- Search and filter.
- Review investigation status.
- View evidence and timeline.

### 3. AI Investigation
- Natural-language incident input.
- Investigation progress.
- Agent activity.
- Diagnostic findings.
- Root cause analysis.
- Confidence and alternative causes.
- Evidence references.

### 4. Approval Center
- Pending remediation requests.
- Proposed action.
- Parameters and target environment.
- Risks and expected impact.
- Approve or reject.
- Approval history.

### 5. Knowledge Base
- Browse runbooks.
- Search historical incidents.
- View retrieved references.

### 6. Audit Trail
- Incident event history.
- Agent activity.
- Tool execution.
- Approval records.
- Remediation outcomes.

### 7. Analytics and Evaluation
- Incident trends.
- Root cause categories.
- Resolution metrics.
- Evaluation benchmark results.
- Plain LLM versus OpsPilot comparison.

Use a professional IT operations dashboard design with clear navigation, readable charts, status indicators, and responsive layouts.

**Deliverable:** A polished, functional dashboard connected to real backend data.

## PHASE 12 – Security, Reliability, and Final Validation

**Objective:** Prepare the system for a reliable demonstration and future extension.

Validate:

- API authentication and authorization.
- Secure secret management.
- Input validation.
- File upload validation.
- File size restrictions.
- Safe log parsing.
- Database access controls.
- Remediation allowlists.
- Approval enforcement.
- Production-target prevention.
- Audit integrity.
- Agent execution limits.
- LLM timeouts and failure handling.
- Rate limits and token budgets.
- Error handling and recovery.
- Docker service health.
- Unit, integration, and end-to-end tests.

Create final documentation:
- Setup instructions.
- Docker deployment instructions.
- Architecture overview.
- Agent workflow documentation.
- API documentation.
- Security documentation.
- Fault injection instructions.
- Evaluation methodology.
- Known limitations.
- Demo instructions.

**Deliverable:** A tested, documented, reproducible OpsPilot demonstration environment.

---

# 5. Mandatory Development Workflow

Follow this development workflow strictly.

**Do not attempt to implement all phases at once.**

For every phase:

1. Explain the implementation plan.
2. Identify the files and components that will be created or modified.
3. Implement only the current phase.
4. Run relevant tests.
5. Fix errors introduced by the implementation.
6. Report completed work.
7. Report actual test results.
8. List known issues and remaining work.
9. Update `IMPLEMENTATION_CHECKLIST.md`.
10. Stop and wait for my explicit approval before starting the next phase.

Do not automatically continue to the next phase.

Do not interpret silence, a successful test, or a completed task as approval.

Only proceed when I explicitly approve the next phase.

If a technical limitation requires a change to the roadmap, explain the reason and propose the change before making major architectural decisions.

# 6. Project Quality Requirements

Throughout development:

- Write modular, readable Python code.
- Use type hints and Pydantic validation.
- Keep business logic separate from API routes.
- Keep agent logic separate from diagnostic tools.
- Keep prompts versioned and maintainable.
- Use structured logging.
- Handle exceptions explicitly.
- Avoid duplicated code.
- Add meaningful tests.
- Keep configuration environment-driven.
- Document important design decisions.
- Never expose secrets in logs or source code.
- Never claim a feature works without testing it.
- Never fabricate test results or benchmark scores.
- Prefer simple, reliable implementations over unnecessary complexity.

# 7. Final Definition of Done

OpsPilot is considered complete when it can:

1. Accept a natural-language IT incident.
2. Create and track an incident.
3. Dynamically plan an investigation.
4. Collect real application logs and operational metrics.
5. Inspect a real PostgreSQL database.
6. Run specialized LangGraph agents.
7. Retrieve relevant operational knowledge.
8. Correlate evidence across sources.
9. Identify and explain probable root causes.
10. Show supporting evidence and confidence.
11. Recommend safe corrective actions.
12. Require explicit human approval.
13. Execute only allowlisted actions against the test environment.
14. Verify whether remediation worked.
15. Maintain a complete audit trail.
16. Generate incident reports.
17. Evaluate performance against a plain LLM baseline.
18. Present the system through a professional Streamlit dashboard.

The first priority is a reliable, complete end-to-end workflow. The remaining features should be added progressively without compromising security, reliability, or explainability.

---

# 8. Your First Task in Antigravity

Start by inspecting the existing workspace.

Then:

1. Summarize the current workspace state.
2. Create `PROJECT_PLAN.md`.
3. Create `ARCHITECTURE.md`.
4. Create `IMPLEMENTATION_CHECKLIST.md`.
5. Create the initial project directory structure.
6. Propose the Phase 1 implementation plan.
7. Identify dependencies and setup requirements.

**Do not start Phase 2 or implement future phases.**

Implement Phase 1 only after presenting the plan, then test it and report the results.

Finally, stop and wait for my explicit approval before proceeding.

**Remember: Build OpsPilot as a real, evidence-driven Agentic AI IT Operations product—not merely a chatbot demo.**

---

# Amendments

1. Build a minimal knowledge base before Phase 5.
2. Add basic approver authentication in Phase 4.
3. Fault injection must not reveal the fault name in logs, metrics or APIs visible to agents.
4. If remediation is impossible through allowlisted endpoints, mark the incident `REQUIRES_HUMAN_REVIEW`.
5. Evaluate three systems: single LLM call, single agent with tools, and multi-agent.
6. Start with 5 fault scenarios. Add others only after these pass.
7. Merge the Knowledge Retrieval and Historical Incident agents. Use an LLM only where judgment is needed.
8. After Phase 8, add verified operator feedback as incident memory, disabled during the main benchmark.
