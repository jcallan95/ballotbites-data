# Candidate profiles

One file per candidate, named `<slug>.json` (the slug is the candidate's name in lowercase with dashes, e.g. `jon-ossoff.json`). Copy `_template.json` to start.

## Rules every entry follows

1. **Sourced.** Every entry needs a source with a title, publisher and an `https` link. Entries without one are not shown.
2. **Primary sources first.** Prefer the candidate's own words and records: official sites, speeches, Congress.gov or state legislature votes, signed laws, filed bills, court filings.
3. **Neutral wording.** Describe what the candidate said or did, in plain words. No praise, criticism, grades, labels, or loaded terms. The same format and length for every candidate.
4. **Dated.** Give the date of the statement, vote or policy so readers can see how recent it is.
5. **Brief.** Each category's `summary` is 40 words or fewer: a reader should understand it in 30 seconds.
6. **Four kinds of entry** under each of the 10 categories: `position` (stated position), `policy` (proposed policies), `votes` (voting history), `statements` (previous statements). Leave a list empty when there is nothing sourced to add. Never fill a gap from memory.

Run `python3 scripts/validate-profiles.py` before committing to check the format.
