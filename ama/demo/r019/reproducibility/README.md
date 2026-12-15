# R019-A evidence correction

R019 code unchanged (SHA-256 03e2fa8a88ec138fc66f6888fafb31534d46e707a20ce1bbb852e1646109becf). Historical R006 raw receipt had its digest under sha256; R005 lacked it. R005 (43) and R006 (30) freshly executed with digest before loading source; 346 other historical checks are bound by the original individual receipts. 419/419 bound regression assertions; 28/28 R019 checks; additional R004 54 positive and 5 adversarial checks kept separate. All synthetic, offline, mocked storage. No real server authority or consent.

From repository root at this commit, install Python 3, Playwright and Chromium (set CHROMIUM_PATH if not /usr/bin/chromium; R004 browser audit uses /usr/bin/chromium and Node.js). Run:

```sh
python ama/demo/r019/reproducibility/run_regressions.py . ./r019a-results
python ama/demo/r019/AMA_R019_TEST_RUNNER.py ama/demo/r018/index.html ama/demo/r019/index.html ./r019a-new
python ama/demo/r019/reproducibility/runners/R004_BROWSER_AUDIT.py ama/demo/r019/index.html ./r019a-r004
python ama/demo/r019/reproducibility/runners/R004_ADVERSARIAL_R019.py ama/demo/r019/index.html ./r019a-r004-adversarial
```

Patch verified locally: copy R018 HTML, apply AMA_R018_R019.patch, compare SHA-256 with R019. The R004 browser runner adds the explicit confirmation click required since R006, keeping original 54 assertions. The adversarial runner retests F01-F05 in current workflow. No modification of R019 application source. Historical suite identifiers R006_REGRESSION (R005-derived) and R006_TEST retain their names. The local free-text personal-data detection feature was not implemented by R019; this is development debt, not a server blocker.
