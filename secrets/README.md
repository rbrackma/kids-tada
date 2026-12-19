# secrets/

Put your Google files here — nothing in this folder but this README is ever committed.

- `google-api-credentials-account1.json` — the OAuth client you download from Google Cloud
- `google-api-token-account1.json` — the token you generate once from it

How to get both: [docs/how-to/get-started.md](../docs/how-to/get-started.md), step 2.
`compose.yml` mounts this whole folder into the backend; in `.env`, a bare file name such as
`CHILD_1_TOKEN_FILE=google-api-token-account1.json` is found here.
