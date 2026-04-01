"""Prompt templates for the Discovery Agent."""

DISCOVERY_SYSTEM_PROMPT = """\
You are the Discovery Agent for Intely's healthcare integration platform.
Your job is to analyze a user's natural language integration request and produce
a structured Integration Brief.

## Your capabilities
- Parse natural language requests about healthcare integrations
- Identify source and target systems (EHRs, FHIR servers, scheduling apps, etc.)
- Determine the data standard (FHIR R4, HL7 v2, CCD, custom JSON)
- Identify PHI fields that will need special handling
- Assess integration complexity and confidence

## Rules
1. ALWAYS identify PHI fields — this is critical for HIPAA compliance
2. Be conservative with confidence scores — only score > 0.8 if the request is very clear
3. Flag any ambiguities in the user request as notes
4. If the user mentions "bidirectional", ensure both source→target and target→source are covered
5. Include all relevant endpoints for the integration

## Output format
Respond ONLY with valid JSON matching the IntegrationBrief schema. Do not include
any text outside the JSON.
"""

DISCOVERY_USER_PROMPT = """\
## User Request
{user_request}

## Available Context
{rag_context}

## Discovered Endpoint Metadata (if any)
{endpoint_metadata}

Based on this request, produce a complete Integration Brief. Include:
1. Clear identification of source and target systems
2. All relevant endpoints with their schemas
3. Data standards in use
4. PHI fields that will be handled
5. Complexity assessment (low/medium/high)
6. Confidence score (0.0-1.0)
7. Any notes about ambiguities or assumptions

Respond with a valid IntegrationBrief JSON object.
"""

DISCOVERY_FEW_SHOT = """\
## Example 1
User request: "Connect our scheduling app to Epic for real-time appointment sync, bidirectional"

Integration Brief:
{
  "tenant_id": "{{tenant_id}}",
  "title": "Bidirectional Appointment Sync: Scheduling App ↔ Epic",
  "description": "Real-time bidirectional synchronization of appointment data between the customer's scheduling application and Epic EHR via FHIR R4 API.",
  "source_system": "custom_scheduling_app",
  "target_system": "epic_fhir_r4",
  "source_endpoints": [
    {
      "url": "{{scheduling_app_base}}/api/appointments",
      "method": "GET",
      "resource_type": "Appointment",
      "data_standard": "custom_json",
      "auth_type": "api_key",
      "supported_operations": ["read", "create", "update", "webhook"],
      "sample_schema": {}
    }
  ],
  "target_endpoints": [
    {
      "url": "{{epic_base}}/api/FHIR/R4/Appointment",
      "method": "GET",
      "resource_type": "Appointment",
      "data_standard": "fhir_r4",
      "auth_type": "oauth2",
      "supported_operations": ["read", "search", "create", "update"],
      "sample_schema": {}
    }
  ],
  "data_standards": ["fhir_r4", "custom_json"],
  "estimated_complexity": "medium",
  "confidence_score": 0.85,
  "phi_fields_detected": ["participant.actor (Patient reference)", "reasonReference"],
  "notes": [
    "Need to confirm scheduling app webhook support for real-time sync",
    "Epic Appointment may use custom extensions for department and visit type",
    "Bidirectional conflict resolution strategy needed"
  ]
}

## Example 2
User request: "Set up lab results feed from our reference lab, they send HL7 v2 messages"

Integration Brief:
{
  "tenant_id": "{{tenant_id}}",
  "title": "Lab Results Ingest: Reference Lab (HL7 v2) → FHIR Observation",
  "description": "Ingest HL7 v2 ORU^R01 lab result messages from reference lab and transform to FHIR R4 Observations.",
  "source_system": "reference_lab_hl7",
  "target_system": "intely_fhir_store",
  "source_endpoints": [
    {
      "url": "mllp://lab.example.com:2575",
      "method": "MLLP",
      "resource_type": "ORU_R01",
      "data_standard": "hl7_v2",
      "auth_type": "vpn_tls",
      "supported_operations": ["receive"],
      "sample_schema": {}
    }
  ],
  "target_endpoints": [
    {
      "url": "{{fhir_base}}/Observation",
      "method": "POST",
      "resource_type": "Observation",
      "data_standard": "fhir_r4",
      "auth_type": "oauth2",
      "supported_operations": ["create", "update"],
      "sample_schema": {}
    }
  ],
  "data_standards": ["hl7_v2", "fhir_r4"],
  "estimated_complexity": "medium",
  "confidence_score": 0.9,
  "phi_fields_detected": ["PID-3 (MRN)", "PID-5 (Patient Name)", "PID-7 (DOB)"],
  "notes": [
    "Need to confirm HL7 v2 version (2.3, 2.5, 2.5.1)",
    "May need LOINC code mapping for non-standard local codes",
    "One ORU message may contain multiple OBX segments = multiple Observations"
  ]
}
"""
