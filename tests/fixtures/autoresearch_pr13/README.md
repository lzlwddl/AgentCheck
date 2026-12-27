# PR1.3 controlled developer histories

These eight histories are self-created from the requested A/B description; they
are not original user pages, real training results or independent user samples.
The two eight-row histories share scores, descriptions and learning rates. Only
the final `prepare.py` assignment differs semantically: comment-only versus
10000 → 2500. All Git commits use fixed dates, and maintenance/hooks are disabled.

```bash
python tests/fixtures/autoresearch_pr13/generate.py --out /tmp/pr13-inputs-NEW
python scripts/validate_autoresearch_pr13.py --python /absolute/noneditable/bin/python --inputs /tmp/pr13-inputs-NEW --out /tmp/pr13-reports-NEW
```

For explicit source validation add `--source-root /absolute/checkout`. Browser
checks use `scripts/validate_autoresearch_pr13_browser.py --root /tmp/pr13-reports-NEW
--out /tmp/pr13-browser-NEW` with a separately available Playwright/Chromium.
Every output directory must be new; scanning never runs fixture source files.
