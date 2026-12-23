# secrets/

Keep this folder private: whoever has it can use what is in it. Put your Google files here — nothing you put in this folder is ever committed.

- `google-api-credentials-account1.json` — the OAuth client you download from Google Cloud
- `google-api-token-account1.json` — the token you generate once from it

Kids-TaDa encrypts the token here the first time it uses it, so **keep the original on your computer**. The first file is
only needed on the computer that makes the token: you can delete it from the NAS.

`database.key` appears by itself. It opens the passwords kept in the database, which are encrypted
([ADR-0069](../docs/adr/0069-passwords-in-the-database-are-encrypted.md)). Never put it beside the database or its
backup. If it is lost, only those passwords have to be entered again.

`pronote/` and `schulmanager/` are for the same kind of file: each school module makes its own `database.key` there
([ADR-0071](../docs/adr/0071-school-logins-entered-in-admin.md)). `steam/`, `familysafety/` and `familylink/` hold
a `signin.key` each, for that module's sign-in ([ADR-0076](../docs/adr/0076-sign-ins-in-files-are-encrypted.md)). Keep
the folders even while they are empty.

Where every password is, and how it is protected: [docs/security.md](../docs/security.md).

How to get the Google files: [docs/how-to/get-started.md](../docs/how-to/get-started.md), step 2.
`compose.yml` mounts this whole folder into the backend; in `.env`, a bare file name such as
`CHILD_1_TOKEN_FILE=google-api-token-account1.json` is found here.
