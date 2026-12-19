# Release record

[Handbook](README.md) · [Runbook](runbook.md)

Copy this form into a private release ticket for each space. Keep credentials, data rows, raw plans and restricted SQL out of the ticket. Use a restricted link when more detail is required.

## Candidate

| Evidence | Value to record |
| --- | --- |
| Space key and business owner | |
| Reason and expected user-visible change | |
| Reviewed PR and full Git commit SHA | |
| Previous successful production SHA | |
| QA and production workspace names and space IDs | |
| Data dependencies and deployment references | |
| Changes to warehouse, folders or direct group grants | |

## Before approving production

- [ ] The release is for the intended space. The QA commit matches the reviewed candidate.
- [ ] The plan refers to the correct target. A first creation has explicit authorization and a plan to pin the new ID.
- [ ] Mapped tables, metric views, functions and SQL have been reviewed with the data owner.
- [ ] The QA read-back and smoke test passed. The evaluation covers the required questions with no pending review.
- [ ] The business owner verified critical examples with a representative permission profile.
- [ ] A previous working definition or a first-release recovery plan is available.

| QA evidence | Value to record |
| --- | --- |
| QA job URL and evaluation ID | |
| Correct / total, threshold, pending reviews | |
| Source and QA bundle fingerprints | |
| Acceptance evidence and owner | |
| Approval decision, approver and time | |

## After release

| Production evidence | Value to record |
| --- | --- |
| Run URL, time and deployed space ID | |
| Source and production bundle fingerprints | |
| Read-back and smoke-test outcomes | |
| Effective access verified by | |
| Incident or recovery PR if applicable | |
| First-release ID pin PR if applicable | |

If a post-deployment check fails, record both the deployment and the failure. Assume the new definition may already be serving users until the live space is checked. Follow [rollback](runbook.md#rollback) for a reviewed recovery.
