# gtm-product-signals

**Which accounts should sales review this week?** Replay two prioritization policies against the same historical evidence and the same review capacity.

[Explore the synthetic replay](https://stephenstilwell.github.io/gtm-product-signals/) · [Data contract](docs/inputs.md)

Morgan has two slots. Both queues include Birch. Should Atlas or Cove get the other slot? Pick one, reveal the next 60 days, then advance to the second Monday. Try another slot or remove Delta's follow-up. The portfolio view has 1,500 synthetic accounts across eight sellers.

## Local analysis

Requires Python 3.11–3.13. From a checkout, install into a virtual environment with `python -m pip install .`. The engine runs offline. Keep actual exports in a local directory outside version control.

Start with an `events.csv` containing `account_id,actor_id,event_name,occurred_at`. Use timestamps with offsets and stable actor IDs. Choose a completed action that indicates real use.

```sh
gtm-signals inspect local/input --action workflow_completed --cutoff 2026-06-01T09:00:00Z
gtm-signals review local/input --action workflow_completed --cutoff 2026-06-01T09:00:00Z -o local/review
```

Open `local/review/report.html`. Review the evidence, verify existing deals and owners, and inspect `unresolved.csv`. Without CRM state the queue is a research list. To compare adjacent 14-day windows, attest to complete observation with `--complete-from 2026-05-04T09:00:00Z` or provide coverage intervals. Missing history otherwise leaves growth blank.

## Reproduce the replay

Use a fresh destination for each command. The fixture writes the complete example contract. Scoring never reads milestone files.

```sh
gtm-signals fixture local/example
gtm-signals replay local/example -o local/decisions
gtm-signals evaluate local/example --run local/decisions/run.json --audit 2026-08-15T09:00:00Z -o local/audit
gtm-signals demo local/demo
```

The demo command generates a self-contained synthetic HTML application. The Python API accepts the same input directory.

```python
from gtm_signals import replay, evaluate

run = replay("local/example", overrides={"2026-06-01T09:00:00Z": {"Morgan": 3}})
comparison = evaluate(run, "local/example", "2026-08-15T09:00:00Z")
print(comparison["summary"])
```

**Interpretation.** The baseline ranks by active people. The challenger puts growing teams first and fills unused slots using baseline order. Selections start independent 63-day cooldowns. Each policy can earn one credit per account for a new enterprise opportunity created after selection and qualified within 60 days. Compare credits per 100 available slots and check the excluded population. Historical associations cannot establish incremental revenue from outreach.

## Development

```sh
python -m pip install ".[test]"
python -m pytest
python -m gtm_signals.site
python -m playwright install chromium
python tests/browser.py
```

Windows browser checks default to installed Chrome. Set `BROWSER_CHANNEL=chromium` to use Playwright Chromium. Pages deploys only the synthetic `site/index.html` generated in CI. Contribute a small synthetic counterexample, the decision you expect, and a regression test. Licensed under [Apache-2.0](LICENSE).

---

**Built by Stephen Stilwell**

GTM Engineering · Product Storytelling · Commercial Systems

[Website](https://stephenstilwell.com/) · [LinkedIn](https://www.linkedin.com/in/stilwellstephen/) · [GitHub](https://github.com/stephenstilwell) · [GTM Workbench](https://gtm-workbench-beta.vercel.app/)
