# Data protection note

This is the policy to follow when real resumes are used. The application does not enforce the retention period.

- **Consent:** get written consent before storing a real person's resume. Say what it is used for.
- **Minimum data:** names, contact details and location are not used for scoring.
- **Retention:** delete candidate records and files 6 months after the vacancy closes, unless the person agrees to longer.
- **Deletion on request:** use "Delete candidate", which removes the record, its match results and the stored file.
  Activity log entries are kept and may contain the candidate's name.
- **Reports and research:** anonymise every resume before it appears in the report, a screenshot or a dataset.
- **Third-party AI:** keep `LLM_SEND_PII=false`.
- **Deployment:** set `ALLOW_REGISTRATION=false`, use HTTPS and set `SESSION_COOKIE_SECURE=true`.
