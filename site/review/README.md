# Review documents

A reusable page for collecting structured feedback on a bill, concept memo or any long draft. Reviewers mark a stance, pick presets, and comment on each item. Everything saves in their browser as they go, and they send it when finished.

## Add a document

1. Copy `docs/pa-transit-concepts.json` to `docs/<your-slug>.json` and replace the content.
2. Add an entry to `docs/index.json`.
3. Open `/review/?doc=<your-slug>`.

Item kinds: `text` (stance buttons plus comment; set `"stance": false` for background-only items) and `choice` (radio options with `k`, `label`, `detail`, optional `lean`). Every item can carry `plain` (a plain-English explainer) and `prompt` (the comment prompt).

## Collect responses (one-time, about 5 minutes)

1. Create a Google Form with three short-answer or paragraph questions: Reviewer, Document, Responses.
2. Link it to a Google Sheet (Responses tab, Link to Sheets).
3. In the form menu choose "Get pre-filled link", fill each field with a dummy value, and copy the link. Note the `entry.NNNN` ids.
4. Put the form's `.../formResponse` URL in `config.json` as `formUrl`, and the three ids in `fields`.

Reviewers who cannot use the Send button can use "Copy my responses" and email the text, or "Copy link with my picks".

## Synthesis

Responses are keyed by item id and the latest submission per reviewer wins. Read the Sheet, group comments by item, and draft revised language from there.

## Privacy

Merged pages are public on GitHub Pages, though not listed. Treat the link as semi-public and keep sensitive drafts elsewhere.
