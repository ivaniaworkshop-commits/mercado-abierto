# R019-C: historical provenance, adversarial privacy gate and independent CI

R019 application bytes unchanged. `HISTORICAL_PROVENANCE.json` classifies all 14 suites. The 80-case local privacy gate supersedes v2: 46 negative pattern cases (including mixed contexts and second public note), 27 isolated benign cases, 3 matching-token confirmation probes and the four contract green behaviors. Observed R019: 30/80, expected RED; not a product acceptance pass.

Strict candidate: `python ama/demo/r019/reproducibility_v3/PUBLISH_PRIVACY_GATE.py ama/demo/r020/index.html ./privacy.json`. To reproduce the known failing R019 baseline, use `--expect-baseline ama/demo/r019/reproducibility_v3/PUBLISH_PRIVACY_RED.json`; this compares the complete report, not only counts.

Independent workflow uses one job per suite (14 historic/updated, R019, expected RED privacy). Each emits CI receipt with exact checkout SHA, run, attempt, browser, source and runner digest and per-file receipt hashes. It triggers on branch push; additional strict R020 privacy job runs only if its HTML exists. Baseline CI is not full R020 regression certification. No deployment, real PII, secrets, actual payments or permission changes. Actions major version tags are not content-pinned; Playwright version is pinned. Workflow execution and receipt verification are distinct from publishing its YAML.

Local entry point in a checkout: `python ama/demo/r019/reproducibility_v3/ci_replay.py R019_TEST ./local-r019`. All historical v1/v2 files are preserved. Local execution does not satisfy REPRODUCED_BY_OTHER. See CI_OBSERVATION_QUEUE.json.
