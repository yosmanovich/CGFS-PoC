# CGFS V1.0 ADO Import Playbook

## 1) What this package contains
- `docs/ado_v1_work_items.csv`: Detailed V1.0 backlog (Epic/Feature/User Story/Task) with priorities, estimates, tags, and sprint mapping.
- This file is intentionally import-safe for Azure DevOps CSV import using standard fields.

## 2) Prerequisites for PM/PjM
- Project and Team already created in Azure DevOps.
- Area Path exists: `CGFS MVP`
- Iteration paths exist:
  - `CGFS MVP\\Sprint 1`
  - `CGFS MVP\\Sprint 2`
  - `CGFS MVP\\Sprint 3`
  - `CGFS MVP\\Sprint 4`
  - `CGFS MVP\\Sprint 5`
  - `CGFS MVP\\Sprint 6`

## 3) Recommended import sequence
1. In Azure DevOps Boards, open **Queries** → **Import Work Items** (CSV).
2. Import `docs/ado_v1_work_items.csv`.
3. Map fields exactly:
   - Work Item Type → Work Item Type
   - Title → Title
   - Description → Description
   - Acceptance Criteria → Acceptance Criteria
   - Priority → Priority
   - Story Points → Story Points
   - Tags → Tags
   - Area Path → Area Path
   - Iteration Path → Iteration Path
4. Validate no mapping warnings.
5. Complete import.

## 4) Building hierarchy after import (fastest method)
Because plain CSV import does not reliably set parent-child links at scale, use this 15-minute process:

1. Query all imported items by tag `v1`.
2. Group by title prefix:
   - Epics start with `EP-`
   - Features start with `FE-`
   - Stories start with `US-`
   - Tasks start with `TSK-`
3. For each Feature, add parent Epic using tag convention in `Tags`:
   - Example tag on feature: `epic:EP-03`
4. For each User Story, add parent Feature using tag convention:
   - Example: `feature:FE-03.02`
5. For each Task, add parent Story or Feature using tag convention:
   - Example: `story:US-03.02.01`
6. Save a shared query per Epic for ongoing governance.

## 5) Planning conventions (must keep)
- Priority: `1` = launch critical, `2` = important but can sequence later in milestone.
- Story Points:
  - User Story: 2, 3, 5, 8 only
  - Task: 1, 2, 3 only
- Tags:
  - `v1` identifies launch scope
  - domain tags: `platform`, `security`, `data`, `chat`, `frontend`, `sre`, `qa`, `release`

## 6) Governance checkpoints (milestone exits)
- M0 (Week 1-2): architecture/security baseline approved.
- M1 (Week 3-4): environments + CI/CD operational.
- M2 (Week 5-6): data contracts and tool APIs hardened.
- M3 (Week 7-8): chat and dashboard UX stable.
- M4 (Week 9-10): SRE, alerts, runbooks, compliance controls complete.
- M5 (Week 11-12): UAT signoff, cutover rehearsal, go-live readiness met.

## 7) Release gate checklist (copy into ADO)
Create a checklist on the release feature:
- [ ] No Sev1/Sev2 open defects in V1 scope
- [ ] Contract tests passing in CI
- [ ] E2E retrieve→visualize tests passing
- [ ] SLO dashboard and alerts active
- [ ] Security signoff complete
- [ ] UAT signoff attached
- [ ] Rollback rehearsal evidence attached

## 8) Risk register starters (create as ADO Risks)
- Identity integration lead-time risk.
- Network/private endpoint approval risk.
- Data quality and ownership ambiguity risk.
- Security review queue latency risk.
- UAT stakeholder availability risk.

## 9) First week execution plan for PM
- Day 1: import CSV and establish hierarchy links.
- Day 2: validate area/iteration assignments and capacity.
- Day 3: dependency mapping and RAID setup.
- Day 4: sprint 1 planning with engineering leads.
- Day 5: milestone baseline review and approval.

## 10) Ownership model (RACI-lite)
- PM/PjM: backlog hygiene, dependency tracking, milestone governance.
- Engineering lead: technical sequencing and quality gates.
- Security lead: auth/secrets/compliance signoff.
- QA lead: contract/E2E/performance gate evidence.
- Ops/SRE lead: alerting/runbooks/hypercare readiness.
