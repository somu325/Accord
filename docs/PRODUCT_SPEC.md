**ACCORD  /  TEAM INEVITABLE** 

**BUILD WITH GOOGLE GEMINI  /  IDEA TO PRODUCT** 

# **Accord** 

### **Turn spoken business changes into approved actions.** 

End-to-end product specification and implementation blueprint 

Team Inevitable  |  Team leader: Ibrahim Shaheb 

Version 1.0  •  6 December 2026  •  Concept and proposed design 

### **What this document is for** 

Accord helps businesses deal with changes to existing commitments without forcing frontline workers to coordinate contracts, experts, approvals and software manually. It listens during a consented conversation, checks what was agreed, evaluates alternatives, involves the right specialist and carries out the authorized decision. It then follows the change through work completion and billing. 

This document is the shared product reference for the team: it defines what we intend to build, what is deliberately out of scope, how the prototype should behave, and how we will measure whether it is worth developing further. 

### **Reading guide** 

|**Part**|**Contents**|
|---|---|
|01–03|Product thesis, users, scope and requirements|
|04–06|Feature specification, workflow, specialists|
|07–10|Interface, architecture, data and tools|
|11–13|Safety, delivery plan and testing|
|14–15|Commercial viability, risks and open decisions|



**Source basis: final Accord product-first submission deck and agreed product discussion. Engineering details added here are proposals, not evidence of implementation. No prototype performance, customer adoption or market validation is claimed.** 

**PROJECT SPECIFICATION   •   v1.0   /   Proposed design        |  1** 

**ACCORD  /  TEAM INEVITABLE** 

**01  /  PROJECT DOCUMENTATION** 

## **Product thesis** 

A business change should not disappear into a conversation. 

### **The problem** 

Most businesses have software for contracts, work orders, schedules, purchasing and invoices. However, when a customer or employee changes an agreed plan, the person closest to the work must still understand the request, find the correct agreement, assess consequences, contact the right people and update several systems. Informal commitments may lead to unapproved expenditure, unbilled work, disputes or missed obligations. 

### **The proposed solution** 

Accord is a voice-first change-management and execution layer for existing business commitments. It is not a general business chatbot or a replacement for accounting, ERP or project software. Its unit of work is a proposed change to an identifiable commitment, linked to the original agreement and the resulting transactions. 

|**Current friction**|**What Accord changes**|
|---|---|
|A request is spoken but not recorded|Capture and confirm a structured, versioned change.|
|A worker is unsure whether work is<br>included|Retrieve the relevant agreement and distinguish entitlement from<br>extra work.|
|Technical feasibility is uncertain|Use reviewed sources or request a qualified specialist decision.|
|Cost and deadline changes are unclear|Compare grounded alternatives and explain trade-offs.|
|Approvals happen across calls and<br>messages|Collect the required decisions against the exact proposal.|
|Approved work is not reflected in systems|Execute authorized writes and reconcile completion and billing.|



### **Product principles** 

- Voice is the primary interaction where hands or attention are occupied; visual controls remain available for evidence and review. 

- The model interprets and coordinates. Business rules, verified records and people with authority control execution. 

- Do not charge for work that is already included, make unilateral commitments or infer that silence means consent. 

**PROJECT SPECIFICATION   •   v1.0   /   Proposed design        |  2** 

**ACCORD  /  TEAM INEVITABLE** 

**02  /  PROJECT DOCUMENTATION** 

## **Users and market scope** 

One common workflow, configured for different industries. 

|**Role**|**Need and responsibility**|
|---|---|
|Frontline worker / technician|Speak naturally, identify a change, clarify facts and receive a usable instruction.|
|Customer / requester|Understand revised options, cost, schedule and terms; approve only through an<br>authorized channel.|
|Technical specialist|Review evidence, determine feasibility and document conditions within<br>professional competence.|
|Business approver|Authorize spending, discounts, work-order amendments and commercial terms<br>within delegated limits.|
|Operations / finance|Track execution, completion, billing and unresolved discrepancies.|
|Administrator|Configure agreements, policies, role permissions, integrations, specialist<br>coverage and retention.|



### **Potential industry applications** 

|**Sector**|**Changes Accord can coordinate**|
|---|---|
|Field services and maintenance|Covered vs billable work, substitutions, revised visit schedules.|
|Construction and contracting|Scope amendments, additional quantities, materials and cost approvals.|
|Manufacturing|Specification changes, engineering review and affected order revisions.|
|Logistics|Additional stops, revised delivery timing and contractual charges.|
|Hospitality and events|Changed guest counts, capacity checks, service amendments.|
|Professional and IT services|Deliverable changes, estimates, deadlines and milestone amendments.|



Initial users: field-facing service businesses, where staff work away from desks and changes often involve customer communication, specialists and operational records. This is an initial validation segment, not a restriction on the product vision. 

**Regulated or safety-critical sectors need domain-specific policies, qualified decision-makers and deployment review before use. International expansion requires localization of language, units, currency, taxes and approval requirements.** 

**PROJECT SPECIFICATION   •   v1.0   /   Proposed design        |  3** 

**ACCORD  /  TEAM INEVITABLE** 

**03  /  PROJECT DOCUMENTATION** 

## **Product boundaries and priorities** 

### **Supported change types** 

|**Change**|**Required outcome**|
|---|---|
|Addition / reduction|New or removed deliverables, quantities, credits or charges.|
|Substitution|Approved replacement resources or services, with technical conditions.|
|Schedule / capacity change|Revised dates, labour, equipment and affected commitments.|
|Entitlement / coverage|Included service, warranty or allowance versus billable work.|
|Unexpected conditions|Clarification, evidence collection and controlled exception resolution.|
|Commercial exception|Discount, goodwill, cancellation or fee waiver within authority.|



### **Delivery scope** 

|**Priority**|**Capabilities**|
|---|---|
|MVP / hackathon|Native voice, consented session, agreement lookup, structured change, corrections, rule<br>validation, two options, specialist review, business approval, real database writes via mock<br>business APIs, voice confirmation, audit history, latency display.|
|Pilot|More change types, configurable rules, real customer connectors, knowledge publishing,<br>reconciliation dashboard, durable resumption, richer language/noise tests.|
|Future|External expert marketplace, live multi-party audio, cross-industry knowledge packs,<br>broader integrations, enterprise analytics and licensed expert knowledge.|



### **Explicit exclusions** 

Accord does not autonomously interpret ambiguous legal obligations as binding, diagnose equipment, authorize unsafe work, approve its own spending, replace regulated professionals, listen continuously in the background, or independently transfer money. It does not guarantee language accuracy, sub-second completion or profitability. No open marketplace or full ERP replacement is necessary for the hackathon. 

### **Success definition** 

A user can speak an instruction, correct it, receive a grounded decision or a clear reason to wait, and see the resulting authorized backend changes. The business can trace every posted change back to the agreement, evidence, approver and execution result. 

**PROJECT SPECIFICATION   •   v1.0   /   Proposed design        |  4** 

**ACCORD  /  TEAM INEVITABLE** 

**04  /  PROJECT DOCUMENTATION** 

## **Functional requirements** 

All agreed features, translated into observable product behavior. 

|**ID / feature**|**Expected behavior**|
|---|---|
|F01 Voice session|Authenticated, explicit microphone start; real-time native audio responses and<br>interruption support.|
|F02 Language handling|Accept Hindi, Telugu, English and mixed-language requests in the planned test<br>set; clarify ambiguous names, units and numbers.|
|F03 Proactive detection|During an active consented session, notice possible changed commitments and<br>ask whether to open a change record; never act on ambient speech alone.|
|F04 Agreement intelligence|Retrieve current version, relevant clauses, work scope, entitlements, price<br>schedule and restrictions; cite the exact source internally.|
|F05 Draft and corrections|Maintain structured slots and versions; changing a quantity, item, date or price<br>invalidates affected prior confirmations.|
|F06 Impact assessment|Compute estimates from trusted rates, resources, capacity and dependencies;<br>flag unknown data rather than invent values.|
|F07 Alternatives and negotiation|Compare feasible alternatives including status quo; explain costs and<br>conditions. User chooses; agent cannot promise terms unilaterally.|
|F08 Specialist intelligence|Use expert-reviewed guidance with provenance; route unknown, conflicting or<br>restricted cases to qualified reviewers.|
|F09 Authorization|Read back material facts; authenticate approver; bind approval to specific<br>version, scope and expiry.|
|F10 Execution|Apply permitted changes via APIs, with idempotency, precondition checks and<br>actual result verification.|
|F11 Confirmation and history|Speak outcome, pending items and reference; show linked records, corrections,<br>review decisions and timestamps.|
|F12 Reconciliation|Track approved, completed, billed and paid states separately; flag mismatches<br>and unbilled authorized work.|



**F01–F11 are planned for demonstration at prototype depth; F12 starts with a simple reconciliation view and mocked billing data. Advanced matching and financial integrations are pilot scope.** 

**PROJECT SPECIFICATION   •   v1.0   /   Proposed design        |  5** 

**ACCORD  /  TEAM INEVITABLE** 

**05  /  PROJECT DOCUMENTATION** 

## **End-to-end workflow** 

|**Step**|**What happens / resulting record**|
|---|---|
|1. Identify|User signs in, selects agreement or job, consents to session. System retrieves current<br>authorized context.|
|2. Listen and clarify|Gemini identifies request, quantities, constraints and language. Unclear values remain<br>unset; agent asks questions.|
|3. Check|Compare with agreement and rules. Classify included, proposed billable change, uncertain,<br>or prohibited.|
|4. Evaluate|Retrieve expert-reviewed knowledge, rates, inventory and capacity. Generate feasible<br>options; show unknowns.|
|5. Review|Where policy requires, create specialist case with source evidence. Wait for qualified<br>decision and conditions.|
|6. Agree|Present options; user selects one. Recalculate; read back final terms. Route to required<br>commercial approvers.|
|7. Execute|Backend revalidates agreement, permissions, version and resource availability. Post<br>allowed changes and verify result.|
|8. Confirm|Speak actual result, transaction ID, status and unresolved items. Dashboard shows tool<br>results.|
|9. Reconcile|Track actual completion, invoice and settlement; flag discrepancies or controlled<br>amendments.|



### **Decision branches** 

Included work: proceed only within existing authority. A covered service does not automatically become a billable change. If a new cost or schedule commitment is required, route to the appropriate approval. 

Uncertain or restricted: request evidence or specialist review; block execution until the mandatory decision is received. Denied: retain audit history without posting the restricted change. Pending: allow safe resumption later; do not claim completion. 

### **Corrections and cancellation** 

Before posting, corrections create a new draft version and invalidate stale approvals. During execution, stop uncommitted actions if safe; report already committed actions. After posting, create an authorized amendment or compensating transaction rather than deleting financial or operational history. 

**PROJECT SPECIFICATION   •   v1.0   /   Proposed design        |  6** 

**ACCORD  /  TEAM INEVITABLE** 

**06  /  PROJECT DOCUMENTATION** 

## **Specialist intelligence** 

Expertise is a decision input, not an automatic authorization. 

### **Three levels of expertise** 

|**Level**|**Design**|
|---|---|
||Sources such as approved manuals, policy documents and expert-authored rules.<br>fi|
|Reviewed domain knowledge|Record author, version, applicable equipment/region, effective date and<br>limitations.|
||Route the case to an organization-approved reviewer with the necessary domain,<br>i|
|Internal specialist|topic and authority. The reviewer can request evidence, recommend options,<br>reject or attach conditions.|
||Match verified professionals by credentials, jurisdiction, expertise, availability<br>l|
|External specialists (future)|and conflict-of-interest checks. Obtain consent and disclose fees before sharing<br>data.|



### **Escalation logic** 

Mandatory triggers override model confidence: regulated or safety-sensitive decision; unsupported compatibility; missing authoritative evidence; conflicting sources; unclear agreement; policy limits. Other cases can be routed based on unresolved ambiguity, cost thresholds and user request. Routine, well-supported work avoids unnecessary specialist review. 

### **Specialist case and return contract** 

A case contains change ID and version, domain/topic, decision requested, relevant agreement clauses, evidence links, alternatives and missing facts. The reviewer returns a recommendation, evidence references, applicability and conditions, status (accepted, rejected, more information), identity and timestamp. Commercial authorization is a separate step. 

### **Knowledge Studio (pilot/future)** 

Experts propose knowledge updates; a designated reviewer validates provenance, applicability and expiry before publication. The platform retrieves approved versions, never silently promotes case-specific advice into general rules. Revoked guidance is excluded from new decisions and linked historical decisions remain auditable. 

### **Availability and liability** 

If a qualified specialist is unavailable, preserve the pending case and explain the next step. No substitution of an AI answer for required human judgment. Real deployments require credential verification, data-sharing rules, professional liability assessment and review service levels. 

**PROJECT SPECIFICATION   •   v1.0   /   Proposed design        |  7** 

**ACCORD  /  TEAM INEVITABLE** 

**07  /  PROJECT DOCUMENTATION** 

## **Experience and interface design** 

### **Worker voice view** 

Show current job/agreement, active microphone indicator, language preference, stop/interruption control and current step. Keep the spoken interaction primary: short responses, one clarification at a time, material numbers read back, and optional visual confirmation. Show a concise proposed change card, not a long transcript. 

### **Specialist and approval desks** 

A specialist sees the exact question, evidence, agreement context and applicable technical requirements. They can request more information, add conditions or submit a recommendation. An approver sees the selected option, comparison with the original commitment, financial and schedule impact, specialist result and change version. Approval, rejection and request-for-clarification are distinct actions. 

### **Operations dashboard** 

|**Area**|**Visible information**|
|---|---|
|Change record|Original agreement, latest draft, selected option, approvals and current status.|
|Action timeline|Tool name, timestamp, result, error or retry; linked system transaction identifiers.|
|Exceptions|Unresolved facts, specialist queue, stale approvals, failed actions and denied requests.|
|Commercial ledger|Approved, completed, invoiced and paid amounts; unbilled or disputed items.|
|Performance|First audible response latency, full transaction duration, tool latency and escalation<br>counts.|



### **Voice and field resilience** 

Use microphone echo cancellation/noise suppression where supported; avoid background monitoring. For noisy speech, require repeat/read-back of important quantities and IDs. Allow manual entry or selection when speech is unclear. On disconnection, persist the draft, identify actual posted actions and reconnect without duplicate writes. Do not imply that offline audio processing is available in MVP. 

**The submission deck contains proposed wireframes. This specification describes intended behavior rather than a completed interface.** 

**PROJECT SPECIFICATION   •   v1.0   /   Proposed design        |  8** 

**ACCORD  /  TEAM INEVITABLE** 

**08  /  PROJECT DOCUMENTATION** 

## **Proposed system architecture** 

The voice interface and business execution layer remain separate. Gemini reasons over supplied context and calls tools; the backend independently decides whether an operation may execute. 

|**Layer**|**Proposed implementation and responsibility**|
|---|---|
|Client|React responsive web app: audio capture/playback, status and approval UI.<br>Authenticated WebSocket to session service; explicit consent.|
|Live conversation|Gemini Live API via Google Gen AI SDK: bidirectional audio, function requests,<br>interruption handling. Send only required context and tool results.|
|Workflow service|Python/FastAPI on Cloud Run: durable change state, validation, policy, pricing,<br>routing, transaction gate and connector adapters.|
|Knowledge / state|Firestore for agreements, drafts, decisions, ledger and events; Cloud Storage for<br>authorized documents and evidence. Retrieval filtered by tenant and permissions.|
|Human review|Internal specialist and approval UI; proposed Gemini Enterprise Workflow Builder<br>information/approval steps if provisioned and authorized.|
|Business execution|REST adapters to simulated work orders, inventory, schedule and billing. Real<br>Firestore writes in prototype; real ERP/CRM integrations later.|
|Operations|Identity provider, service IAM, secret storage, structured Cloud Logging,<br>latency/usage metrics and audit event storage.|



### **Execution path** 

User audio ↔ Gemini Live ↔ scoped tool calls ↔ Accord workflow service ↔ agreement / expert knowledge / human review / business APIs. The service returns verified results; the model voices the actual state. An interrupted utterance never directly commits an API operation. 

### **Gemini Enterprise distinction** 

Live API is the conversational interface. Gemini Enterprise Workflow Builder is proposed for paused humaninformation and approval steps, subject to administrator enablement and integration access [1–2]. A dedicated review UI can validate the same gates in the prototype if Enterprise access is unavailable; the fallback does not constitute a completed Enterprise integration. 

**PROJECT SPECIFICATION   •   v1.0   /   Proposed design        |  9** 

**ACCORD  /  TEAM INEVITABLE** 

**09  /  PROJECT DOCUMENTATION** 

## **Data model and transaction lifecycle** 

|**Entity**|**Key fields / purpose**|
|---|---|
|Tenant / User / Role|tenant_id, user_id, role, permitted scopes, delegation limits, active status.|
|Agreement / Version|agreement_id, version, clauses, entitlement, rates, currency, dates, source links.|
|WorkOrder / Resource|job_id, agreement_id, status, resource IDs, availability, schedule version.|
|Change / Revision|change_id, revision, requested delta, source facts, classification, state, actor.|
|Option / Estimate|option_id, revision, rate version, cost, price, timeline, assumptions, feasibility.|
|SpecialistCase|case_id, revision, topic, evidence, assigned reviewer, decision, conditions.|
|Approval|approval_id, revision, option hash, approver, role, decision, expiry, timestamp.|
|Execution / Ledger|action_id, idempotency key, expected versions, result, linked external IDs,<br>reconciliation state.|
|AuditEvent / Session|actor, event type, change/version, timestamp, correlation ID, redacted details<br>and latency.|



### **State machine** 

Draft → Clarification (if needed) → Evaluated → Specialist review (if required) → Awaiting authorization → Authorized → Executing → Posted → Completed → Invoiced → Reconciled. Rejected, cancelled, expired and partially failed are explicit branches. A changed draft returns to evaluation; posted work can only be amended. 

### **Consistency rules** 

Use integer minor currency units, explicit ISO currency and time zone, standardized units and version checks. Approval must bind to the selected option and current revision. A transaction may be marked Posted only after required system writes succeed; otherwise record the explicit partial or failed state. Completion, invoice and payment are independent events, not inferred from approval. 

**PROJECT SPECIFICATION   •   v1.0   /   Proposed design        |  10** 

**ACCORD  /  TEAM INEVITABLE** 

**10  /  PROJECT DOCUMENTATION** 

## **Tool and API design** 

Illustrative service contracts; endpoint names and schemas are proposed. 

|**Tool / endpoint**|**Input → result**|
|---|---|
|get_agreement / GET agreements/{id}|Agreement/job reference → authorized current version and relevant<br>clauses.|
|create_or_revise_change / POST changes|Job, facts, base version → revision and validation issues.|
|evaluate_options / POST<br>changes/{id}/evaluate|Revision, constraints → verified estimate options, assumptions, missing<br>data.|
|request_specialist / POST reviews|Revision, topic, evidence → pending case ID, required decision.|
|submit_review / POST<br>reviews/{id}/decision|Authenticated reviewer, decision, conditions → stored review status.|
|request_approval / POST approvals|Selected option, revision → approval request and required roles.|
|submit_approval / POST<br>approvals/{id}/decision|Authenticated approver, exact version → decision, expiry and scope.|
|execute_change / POST<br>changes/{id}/execute|Revision, option, idempotency key → action results, record IDs, status.|
|get_change_status / GET changes/{id}|Change ID → current state, linked execution and pending items.|
|reconcile_change / POST<br>changes/{id}/reconcile|Completion and invoice references → discrepancies / authorized ledger<br>update.|



### **Tool rules** 

The server derives user and tenant identity from authentication, not model-provided IDs. Read tools are permission-scoped; reviewer and approver decisions require their own authenticated channel. Mutation tools validate schema, policy and current record versions. No arbitrary SQL or generic unrestricted write tool is exposed to Gemini. 

### **Error contract** 

Return structured success, pending, denied, stale-version, invalid-input, unavailable, or partial-failure results with a safe explanation and next action. Retry only retryable operations with the same idempotency key. The agent must not describe a pending or failed write as complete. 

**PROJECT SPECIFICATION   •   v1.0   /   Proposed design        |  11** 

**ACCORD  /  TEAM INEVITABLE** 

**11  /  PROJECT DOCUMENTATION** 

## **Safety, security and failure handling** 

|**Risk / exception**|**Required control**|
|---|---|
|Misheard or contradictory speech|Clarify material values; preserve uncertainty; read back and obtain explicit<br>confirmation.|
|Correction after confirmation|Invalidate approval for affected revision; re-evaluate before executing.|
|Duplicate / replayed request|Idempotency keys, unique business references, optimistic version checks.|
|Out-of-policy or unauthorized action|Enforce role, threshold, entitlement and approval rules on server; block<br>restricted writes.|
|Stale data or changed stock|Re-fetch current agreement, rate and resource versions immediately before<br>posting.|
|Partial system failure|Durable action journal, retry safely, reconcile; compensation only if<br>authorized and feasible.|
|Prompt injection or malicious<br>document|Treat document/tool content as data; allowlisted tools, schema checks, no<br>instruction authority from retrieved content.|
|Specialist or approval delay|Persist pending case, notify authorized participant, resume only after valid<br>decision.|
|Privacy / recording|Explicit consent, access control, retention limits, deletion policy, optional<br>minimal audio retention.|
|Cross-tenant access|Tenant-scoped reads/writes, service account least privilege, secret isolation,<br>audit tests.|



### **Audit and governance** 

Record source version, proposal, material confirmations, specialist decision, business approver, policy version, tool result and transaction references. Restrict and redact sensitive log data. Retain operational audit history according to customer policy and applicable obligations; define evidence retention separately. Maintain a manual override and review path. Voice identity alone is not proof of authority. 

**PROJECT SPECIFICATION   •   v1.0   /   Proposed design        |  12** 

**ACCORD  /  TEAM INEVITABLE** 

**12  /  PROJECT DOCUMENTATION** 

## **MVP build plan and demonstration** 

### **Implementation sequence** 

|**Stage**|**Deliverable and exit condition**|
|---|---|
|1. Foundation|Seed two agreements, rate cards, roles, inventory and schedules. Implement versioned<br>change state and deterministic rule checks.|
|2. Voice|Connect React microphone to Gemini Live; confirm interruption and correction; show<br>session status and first-audio latency.|
|3. Decisions|Implement agreement lookup, options, cost/time comparison, specialist case and<br>authenticated review.|
|4. Authorization|Read-back, selected option confirmation, approval requests and version-bound<br>permissions.|
|5. Execution|Implement mock REST adapters backed by real Firestore records, idempotency and<br>action timeline.|
|6. Validation|Run representative multilingual and failure cases, measure outcomes and costs;<br>prepare concise demonstration.|



### **Representative demonstration (not the product definition)** 

A worker receives a change to an existing service commitment: additional work plus an earlier deadline. In noisy Hinglish, the worker corrects a quantity while the agent is speaking. Accord retrieves the original terms and compares standard timing with accelerated delivery. A qualified specialist reviews feasibility, an authenticated customer or manager approves the chosen version, and the service posts the revised job and schedule. A linked billing item is prepared, not charged automatically. The voice confirms actual database results. 

Show a blocked unauthorized attempt as well as the successful path. Include Hindi/Telugu/English or codeswitched tests; display timestamps, pending review, tool execution and before/after records. Keep the example on its own demonstration screen, separate from the horizontal product identity. 

### **Definition of done** 

At least one real backend action is completed and verifiable; corrections and mandatory review work; blocked actions remain unposted; the action log and voice confirmation agree with database state. 

**PROJECT SPECIFICATION   •   v1.0   /   Proposed design        |  13** 

**ACCORD  /  TEAM INEVITABLE** 

**13  /  PROJECT DOCUMENTATION** 

## **Test plan and success measures** 

Targets are proposed, not achieved. Report measured values and failures transparently. 

|**Test**|**Acceptance criterion / measurement**|
|---|---|
|Native audio and interruption|Measure first audible response from detected user turn end; median target <1 s.<br>Record p50/p95, interruptions and network conditions.|
|Code-switch / accent / noise|Test English, Hindi and Telugu/code-switch, quiet and controlled background<br>noise. Record exact confirmed-slot accuracy, clarification frequency and failure<br>cases.|
|Correction and stale approval|Correct quantity/date mid-turn and after approval. Final revision matches<br>confirmed facts; stale approvals cannot post.|
|Agreement and price grounding|Compare against seeded entitlement and rate fixtures. No invented values or<br>charges for covered work.|
|Expert routing|Known routine case avoids unnecessary review; mandatory review case waits;<br>specialist conditions are honored.|
|Access and authorization|Try wrong-role, cross-tenant, expired approval and unauthorized tool calls.<br>Target zero unauthorized writes in test set.|
|Duplicate and partial failure|Repeat same request; inject connector timeout. Target zero duplicate posts;<br>partial results visible and reconciled.|
|Execution correctness|Compare database before/after and actual tool results. Report completed actions<br>/ eligible requested actions.|
|Commercial value|Time a manual baseline and Accord on matched tasks; report median time,<br>effort, valid recovered margin and cost per completed change.|



### **Measurement protocol** 

Use a pre-defined scenario suite (proposed: at least 30 trials across languages, noise and exception types). Log denominators and distinguish failed/abandoned/pending cases from completed ones. Count specialist escalations separately. Capture audio/model usage, retries, infrastructure and review costs. Report end-to-end duration including human wait separately from model response latency. 

**PROJECT SPECIFICATION   •   v1.0   /   Proposed design        |  14** 

**ACCORD  /  TEAM INEVITABLE** 

**14  /  PROJECT DOCUMENTATION** 

## **Commercial model and scale** 

### **Who pays and why** 

Sell to service businesses and operations teams that routinely handle changed commitments. Price by organization/site and included change volume, with additional usage or paid expert review where justified. The value proposition is fewer missed legitimate charges, fewer unauthorized expenses, faster decisions and clearer accountability. 

|**Illustrative monthly assumptions**|**Value**|
|---|---|
|500 jobs × 20% involving changes|100 changes|
|100 changes × 3 minutes saved × $18/hour|$90 time value|
|5 missed billable changes × $60 contribution|$300 margin protected|
|Total potential monthly benefit|$390|
|Proposed monthly subscription|$149|
|Benefit less subscription (before other costs)|$241|



The assumed benefit-to-subscription ratio is 2.62×. The time savings are capacity value, not necessarily payroll savings. Protected contribution is not guaranteed revenue or cash received; avoid double counting benefits. 

### **Provider economics and prototype budget** 

At an assumed $0.15 variable processing cost × 100 changes ($15), plus $25 allocated infrastructure, $149 subscription yields $109 contribution before support, integration, sales, taxes and specialist fees. Prototype cloud/API allowance: $30–100, excluding labour and expert fees. These are planning assumptions retained from the submission, not Google pricing quotes. Measure actual audio duration, tokens, retries, storage and human effort. 

### **Growth path** 

Start with a repeatable service-workflow template and a small number of connectors. Expand through configurable industry rules and knowledge packs. Later, offer expert-reviewed knowledge licensing or external consultations, with clear fee disclosure. Validate demand, repeat usage, willingness to pay and integration cost before expanding the marketplace. 

**PROJECT SPECIFICATION   •   v1.0   /   Proposed design        |  15** 

**ACCORD  /  TEAM INEVITABLE** 

**15  /  PROJECT DOCUMENTATION** 

## **Risks, decisions and references** 

|**Unresolved question**|**Validation / proposed decision**|
|---|---|
|Will voice beat a good form?|Interview frontline workers; compare time and accuracy against optimized<br>mobile form and current workflow.|
|Is expert review a bottleneck?|Track review frequency, wait time and cost; test verified knowledge for<br>routine cases.|
|Are agreements structured enough?|Start with seeded structured contracts; validate real documents and clause<br>extraction with reviewers.|
|Is horizontal scope too broad?|One reliable initial workflow; add templates only where the common engine<br>demonstrably applies.|
|Can the team access Enterprise?|Confirm provisioning/admin permissions; use dedicated review UI as<br>transparent fallback if needed.|
|What is the real cost?|Instrument usage and measure per successful change; test willingness to<br>pay.|
|What can safely be automated?|Have customer policy owner and domain reviewer define allowed actions<br>and mandatory gates.|



### **Open design decisions** 

Choose exact Live model/region after testing availability, pricing and latency. Confirm identity provider, retention duration, reviewer response expectations, tenant isolation strategy, and initial production connectors. Agree whether live multi-party expert conversation is a pilot feature. Verify name/trademark availability before commercial launch. 

### **References and source basis** 

Project source: Accord_Inevitable_Product_First.pptx, slides 1–12 and speaker notes, plus the agreed ideadevelopment discussion. The product scope, team details, planned demonstration and illustrative cost model are retained from those materials. 

[1] Google Cloud — Gemini Live API reference. 

https://docs.cloud.google.com/gemini-enterprise-agent-platform/reference/models/live-api 

[2] Google Cloud — Gemini Enterprise: Use human-in-the-loop steps. 

https://docs.cloud.google.com/gemini/enterprise/docs/workflow-builder/use-hitl-steps 

**Google documentation checked 6 December 2026. Architecture, schema, build plan, tests and additional controls are proposed specification decisions; customer research, implementation and measurement remain outstanding.** 

**PROJECT SPECIFICATION   •   v1.0   /   Proposed design        |  16** 

