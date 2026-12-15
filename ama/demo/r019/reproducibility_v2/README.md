# R019-B — genealogy, canonical suite IDs and publication gate

Application R019 is unchanged. The previous R019-A package is preserved as historical evidence (including its obsolete suite ID); this directory is the **active** replay entrypoint. Use `R005_TEST` and `AMA_R005_TESTS.json` for R005. The old ID is not accepted by the active CLI.

## Reproduction

From a checkout of the correction commit, install Python 3, Playwright 1.57.0 and Chromium (`CHROMIUM_PATH` may override `/usr/bin/chromium` for most suites). Node.js is required by the separate R004 browser audit. Do not use optimized Python for historical runners that contain `assert`.

```sh
python ama/demo/r019/reproducibility_v2/run_regressions.py . ./r019b-01 --suites R005_TEST R006_TEST
python ama/demo/r019/reproducibility_v2/run_regressions.py . ./r019b-02 --suites R007_TEST R008_TEST R009_TEST
```

`--list` lists the fourteen canonical IDs. `--suites` takes one or more IDs; omit it for all. `--suite-timeout` sets per-suite timeout in seconds. Use a fresh output directory per batch. Each batch has its own `REPLAY.json`, selected IDs, source/runner/receipt digests and counts. This avoids the previous 200-second aggregate limit and false full-suite claims. No CI configuration was changed; an independent replay is a required gate, not observed here.

## Genealogy and counts

`GENEALOGY.json` records all fourteen original and active runner digests; `assertions/` has AST-normalized assertion inventories, including dynamic loop expressions and recorded execution names for R005–R018. `originals/` and `diffs/` contain recovered original bytes and full diffs for six adapted runners (R004 browser and adversarial, R005–R008). R005 and R004 browser also contain exact original-to-R019-A diffs because their active negative tests were strengthened. Ten later runners are byte-identical to recovered originals. AST equality is not proof of universal semantic equivalence; fixture/route changes have been reviewed explicitly. Recovered local original bytes are not independently timestamped historical records.

R005's former initial-screen check is intentionally superseded by a market-entry check; it is one new/replacement assertion, not a regression. Two R005 denial checks now require no preview/token; the old `!public` alone was vacuous under two-step publication. R004 guest and empty-story checks likewise strengthened. R004 adversarial probes use changed observation criteria and are separate targeted retests, not interchangeable historical regression assertions.

Active R005 and R006 selected replay: 73/73 checks (72 regression, one replacement); R007–R018 retain 346 previously replayed checks with exact source/runner hashes. Thus 418 locally reviewed regression checks + 1 replacement + 28 R019 checks = 447 local suite checks. R004 browser 54/54 newly replayed and R004 five targeted retests separately, not added to 447. No independent replay observed.

## Publication gate

`AMA_PUBLISH_ACCEPTANCE_R020.json` binds the privacy debt to `CART.EDIT.PUBLISH`. The executable RED acceptance suite checks email, telephone and CURP patterns in three public fields plus benign text, using only synthetic fixtures. On unchanged R019 9/9 negative cases fail and 1/1 benign case passes. The nonzero exit is expected for the baseline; it must be zero on the implementing candidate. Additional green tests are mandatory as specified in the contract. This correction does not implement the application gate or close any node.

```sh
python ama/demo/r019/reproducibility_v2/runners/PUBLISH_PRIVACY_GATE.py ama/demo/r019/index.html ./privacy-red.json
```

`AMA_CLOSURE_GATE_R019B.json` defines six ordered gates; `REPRODUCED_BY_OTHER` requires observed independent CI/reviewer replay, not merely self-reproduction or byte review.
