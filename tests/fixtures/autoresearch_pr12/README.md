# PR1.2 supplied diagnostic fixtures

`AgentCheck_PR11_Cases.py` is the user's original diagnostic script, copied byte
for byte. It creates seven synthetic TSV/Git histories and a measured toy demo;
it never executes fixture training code. These are developer controls, not real
experiment histories or user trials. Exit zero means collection completed, not
that every diagnostic observation is satisfactory.

From a fresh checkout with Python 3.11+ and Git, first generate a **new** input tree
outside the checkout using the current source:

```bash
python -c "import runpy; runpy.run_path('tests/fixtures/autoresearch_pr12/AgentCheck_PR11_Cases.py', run_name='__main__')" --out /tmp/agentcheck-pr12-inputs-UNIQUE
```

Then replay exactly those inputs through an explicit noneditable installation,
writing to a second **new** directory:

```bash
python scripts/validate_autoresearch_pr12.py --python /absolute/path/to/noneditable/bin/python --inputs /tmp/agentcheck-pr12-inputs-UNIQUE --out /tmp/agentcheck-pr12-reports-UNIQUE
```

For a source replay, append `--source-root /absolute/path/to/AgentCheck`. To
generate the first input tree with an installed package instead, change directory
to `/tmp` and run `/absolute/path/to/noneditable/bin/python -I
/absolute/path/to/checkout/tests/fixtures/autoresearch_pr12/AgentCheck_PR11_Cases.py
--out /tmp/agentcheck-pr12-inputs-UNIQUE`. Staying outside the checkout also keeps
the supplied script's child CLI processes from importing the checkout.

Optional real Chromium rendering checks use the newly generated report directory
as `--root` in `scripts/validate_autoresearch_pr12_browser.py`, and a separate new
`--out`. That runner needs Playwright and its browser runtime; fixture generation
and CLI replay use the standard library and Git only.

Original SHA256: `9694dbd0205ba05fb00bf5c5349137ac3373bbf989745f367c474e4896d37680`.
The original review text and full development snapshots remain in ignored local
artifacts; reproducing these controls does not require those artifacts.
