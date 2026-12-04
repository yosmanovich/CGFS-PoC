# Installation approaches: executive risk overview

November 17, 2026

Recommendation

The customer already has ADO and an Azure service connection. Pipelines reduce
manual coordination, improve repeatability, and provide clearer installation
evidence. Customer-led installation remains an option for a one-time deployment
when pipeline prerequisites are unavailable.

## Key tradeoffs

| Consideration | Customer-led installation with our support | Customer-run ADO pipeline |
|---|---|---|
| Execution risk | More dependent on installer skills and completing the correct steps | More consistent execution and automated checks; incorrect inputs can still affect the wrong environment |
| Initial readiness | Requires a prepared workstation and skilled installer | Requires pipeline authorization, agent connectivity, and a successful first customer run |
| Customer independence | Greater reliance on our guidance and troubleshooting | Easier repeat installations after handover; customer must own pipeline maintenance |
| Budget risk | Unexpected installation issues can increase support; code remediation is excluded | The reduced 8-hour engineering/testing allowance may be insufficient for the retained scope |
| Shared risks | Azure permissions, policy restrictions, partial deployments, and recovery still require customer ownership | Same risks remain; automation does not provide automatic rollback or production hardening |

## Estimated effort

**Our person-hours only; customer labor, waiting time, and Azure charges excluded.**

| Planning allowance | Customer-led | ADO pipeline |
|---|---:|---:|
| Engineering and testing | Separately estimated if needed | 8 |
| Documentation and delivery | Included in support handover | 6 |
| Customer support | 35 | 8 |
| **Expected total** | **35** | **22** |
| **Including 25% contingency** | **43.75** | **27.5** |

These are alternative planning allowances, not guaranteed savings or fixed-price
commitments. The customer-led estimate covers support; the pipeline estimate also
includes delivery using a customer-directed engineering/testing allowance.

## Conditions for proceeding

1. **Confirm access:** existing Azure deployment capability does not guarantee
   permission to assign roles, upload data, or access the existing Foundry resource.
2. **Prove the installation:** local checks have passed, but a live customer ADO/
   Azure deployment has not been demonstrated in this work. Complete a pilot,
   functional acceptance, and a controlled rerun before relying on repeatability.
3. **Approve scope and ownership:** both approaches deploy a demo, not a
   production-hardened system. Assign a customer operations owner, coordinate
   deployments to avoid overlapping runs, and agree additional effort if blockers
   exceed the allowance.

**Bottom line:** ADO is the preferred repeatable delivery model. Its immediate
decision risks are customer-environment readiness and the compressed delivery
allowance, not whether the customer can operate pipelines.

Estimate details: [customer-led support](install_support_work_items.csv) and
[ADO delivery/support](ado_pipeline_install_estimate.csv).
Implementation and prerequisites: [installation guide](INSTALL.md).
