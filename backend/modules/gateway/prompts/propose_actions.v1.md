Propose follow-up actions for this investigation. Only use these action types:
$action_types

Allowed runbooks for run_runbook (param "runbook"): $runbooks
Keep it to at most 4 actions. Each action needs a short justification grounded in the findings.
Parameters per type:
- create_issue: {"title": str, "body": str, "team": str}
- assign_team: {"team": str, "incident_key": str}
- draft_remediation_plan: {"title": str, "steps": [str]}
- update_incident: {"incident_key": str, "status": str, "root_cause": str}
- request_approval: {"reason": str}
- run_runbook: {"runbook": str, "service": str}

Findings:
$findings
