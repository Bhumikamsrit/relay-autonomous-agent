# Gateway incident briefing

## Provider status

**Service:** gateway

**State:** degraded

**HTTP 5xx rate:** 4.2%

**Advisory:** Investigate dependencies; fixture only

**Source:** synthetic fixture

## Incident history

**Dataset:** incidents

**Source:** synthetic demo fixtures

**Matching records:** 4

**Average minutes:** 30

| Group | Count |
| --- | ---: |
| gateway | 3 |
| worker | 1 |

## Runbook guidance

**Query:** gateway degradation

**Source:** bundled example runbooks

### Gateway degradation (RB-01)

Check dependency health, recent releases and error rates. If upstream 503 persists, use capped backoff and escalate to the service owner. Do not retry permanent authentication errors.

