# Ballot Bites data

The public data behind [ballotbites.com](https://ballotbites.com). The site reads these files live, so a change here goes live in about 5 minutes with no site rebuild.

## What is here
| Path | What it holds |
|---|---|
| `people.json` | Each person: name, photo, party, state, "The Bite", links to official records |
| `profiles/<slug>.json` | The 10 issues for each person (summary, stated positions, policies, votes, statements), every entry with a dated source |
| `votes/<slug>.json`, `key_votes.json` | Key roll-call votes and how each person voted |
| `money/<slug>.json` | Campaign totals and top donors from FEC filings |
| `quiz.json` | The votes shown in the Find your Candidate tool: title, plain-language description, issues, and which roll calls count (edit the wording here) |
| `electoral.json
- `vitals.json` — America's Vital Signs: inflation (CPI YoY), gas, median home price, 30-year mortgage rate, wage growth, unemployment, from FRED public series (built by scripts/build_vitals.py; refreshed daily by .github/workflows/daily.yml)
- `vitals.json` — America's Vital Signs: inflation (CPI YoY), gas, median home price, 30-year mortgage rate, wage growth, unemployment, from FRED public series (scripts/build_vitals.py)
- `trades.json` — House and Senate Periodic Transaction Reports (STOCK Act), stock/option/crypto trades filed in the last ~400 days (scripts/build_trades.py)
- `ap_mcq.json`, `ap_frq.json` — original AP Government practice questions and free-response prompts with rubrics (site repo scripts/build_ap.py)
- `officials.json` — current members of Congress (unitedstates/congress-legislators), governors (NGA roster via Wikipedia) and Cabinet (whitehouse.gov); refreshed daily (scripts/build_officials.py)
- `citizenship.json` — official 2025 USCIS civics test (128 questions) with multiple-choice layer (built by the site repo's scripts/build_citizenship.py; not auto-updated)
- vitals.json and trades.json are refreshed once a day by .github/workflows/daily.yml
- `receipt.json` — fiscal-year federal spending by function from the Treasury Monthly Treasury Statement (built by scripts/build_receipt.py)
- `tax_params.json` — federal tax brackets and payroll-tax figures used to estimate taxes in Your Taxpayer Receipt (update each year)
- `lessons.json` — the Let's Learn lessons (built by scripts/build_lessons.py)
- `race.json` — text and numbers for the My Race campaign game (built by scripts/build_race.py)
- `stand.json` — the 20 "Where do you stand?" questions (plain wording) and the party-platform positions behind each
| `profiles/README.md` | The editorial rules (neutrality, sources, length) |

`<slug>` is the lowercase name with hyphens, for example `jon-ossoff`.

## How to edit a profile
1. Open the file on GitHub (for example `profiles/jon-ossoff.json`) and click the pencil icon.
2. Change the text. Keep the structure: every entry needs `text`, `date` (YYYY-MM-DD) and a `source` with `title`, `publisher` and an `https://` `url`. Each issue `summary` is at most 40 words.
3. Click **Commit changes**. The live site updates in about 5 minutes (GitHub caches files briefly).

If the JSON is malformed, the site falls back to the copy bundled with the last site deployment, so a typo will not take the page down, but your change will not show. A tool like https://jsonlint.com can check a file before you commit.

## Checking files
`python3 tools/validate-profiles.py` checks profile structure (sources, dates, summary length). It expects to run from a folder containing `profiles/` and `people.json`.

## What is not here
Photos live in the website repository (`images/people`), so changing a photo needs a site deployment.

- `careers.json`: Explore Careers content (jobs, military, service academies, ROTC, run for office).
