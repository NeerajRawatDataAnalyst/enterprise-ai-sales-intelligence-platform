# Security

Portfolio implementation. The controls below exist in code and are covered by local tests, but they have not had an independent review or a production deployment.

## Who can do what

| | Administrator | Leadership | Sales Manager | Analyst |
|---|:-:|:-:|:-:|:-:|
| Executive dashboard | yes | yes | | |
| Sales and product analytics | yes | yes | yes | yes |
| Account analytics | yes | yes | yes | |
| Margin and cost | yes | yes | | |
| Sales assistant | yes | yes | yes | yes |
| Pricing assistant | yes | yes | | yes |
| Reports | yes | yes | | |
| Upload and pipeline | yes | | | yes |
| Users and audit log | yes | | | |

Any user can also be limited to certain markets. The matrix lives in [core/rbac.py](../core/rbac.py).

## How it is enforced

1. **API.** Every data route needs a session and a permission. A test walks the full route list to prove none is open.
2. **Data layer.** The repository checks the permission again, adds the market filter as a query parameter, and removes margin fields. Asking for a market outside your scope is refused.
3. **Cloud access.** Each service has its own identity. The API and MCP server can only read the analytics dataset.

The menu hides what you cannot use, but that is only convenience.

## Sign-in

- Google authorisation code flow with PKCE, state and nonce. The server checks the ID token's signature, audience, issuer, expiry and Workspace domain (`hd`), not just the email ending.
- A valid company account is not enough: the user must be registered by an administrator.
- The session cookie is signed, `HttpOnly`, `Secure`, `SameSite=Lax` and lasts eight hours. Role and status are read from the store on use, so a change ends open sessions. Other running instances notice within 30 seconds.
- Signing out ends all of that user's sessions, so a copied cookie stops working.
- Demo sign-in exists only for local use. A deployed service refuses to start with it, or with weak secrets.
- Posts need a custom header, which other sites cannot send.

## AI controls

- Seven read-only tools. No tool accepts SQL, and the model never sees a database credential.
- Tools run with the user's own permissions, so persuading the model gains nothing: a refused market stays refused.
- Tool inputs are checked against fixed lists and limits; queries have time, row and byte limits; results are capped at 50 rows per list.
- A SQL guard parses each statement: one `SELECT`, approved views only, no `SELECT *`, market filter required.
- Every figure in an answer is compared with the tool results. Unmatched figures trigger one correction, then a visible warning. The check covers numbers, not reasoning.
- Every call is written to the audit log.

**Data sent to Anthropic:** the question, the conversation, and the tool results, which can include account names and figures the user may see. Review this with your data owner before using real data.

If Claude's safety system declines a request, the API is set to retry with a fallback model (`fallbacks="default"`).

## Secrets

Terraform creates empty secrets; a person adds the values, so none is in code or Terraform state. GitHub deploys with short-lived tokens. CI scans for committed secrets.

## Review of December 2026

A self-review, not an independent audit. It covered sign-in, sessions, roles, API routes, secrets, cloud identities, queries, MCP permissions, data leakage and prompt injection.

| Finding | Change |
|---|---|
| Unusual characters in the Google callback address caused a server error | Now refused cleanly, with a test |
| An image or link in an assistant answer could have sent data to another site. The deployed site's content policy already blocked images | The portal no longer shows images or active links in answers and report previews |
| No browser rule against using the camera, microphone or location | Added to the portal's web server |

Checked with no change needed: spreadsheet formulas in Excel exports, scripts in HTML reports, routes without a session, forged cookies, questions about markets outside a user's scope, and margin figures reaching the model.

## Known limits

- The API address is public because the portal calls it; it relies on its own checks. Consider Cloud Armor or Identity-Aware Proxy.
- Rate limits are counted per instance.
- Chat history is held by the browser and sent back, so users can edit their own. It has no effect on data access.
- Uploads are checked for type, size and layout, but not scanned for malware.
- The session and MCP secrets are shared keys. Rotating the session secret signs everyone out.
- Looker Studio does not apply the portal's roles; see [looker-studio.md](looker-studio.md).
