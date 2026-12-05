# Cloudflare Workers Builds: statement jobs

The statement jobs Worker is validated and deployed through Cloudflare Workers Builds.
GitHub Actions is not used for this project.

## Worker project

Connect the existing `ipile-statement-jobs` Worker to the
`apostleoffinance/IPILE` repository in Cloudflare Workers Builds.

Configure the project under **Workers & Pages → ipile-statement-jobs → Settings → Builds**:

| Setting | Value |
| --- | --- |
| Production branch | `main` |
| Root directory | `cloudflare/statement-jobs` |
| Build command | `npm install && npm run validate` |
| Deploy command | `npx wrangler deploy` |
| Preview command | `npx wrangler deploy --dry-run` |
| Preview builds | Enabled |

The Wrangler configuration in this root directory names the Worker
`ipile-statement-jobs`. The Cloudflare Worker name must match.

## Build watch paths

Configure build watch paths so statement-worker builds run for changes to:

- `cloudflare/statement-jobs/**`
- `backend/Dockerfile`
- `backend/app/api/v1/imports.py`
- `backend/app/core/config.py`
- `backend/app/models/imports.py`
- `backend/app/services/statement_jobs.py`
- `backend/migrations/versions/0027_statement_extraction_outbox.py`

Do not include unrelated backend files such as the AI provider implementation in
the statement-worker watch paths unless they affect the statement container.

## What each build does

- Pull request / non-production branch: Cloudflare runs the build command and
  the preview command. The preview command uses Wrangler dry-run and does not
  publish or activate a Worker version.
- Production branch (`main`): Cloudflare runs the build command and then
  `npx wrangler deploy`. This deploys the statement jobs Worker and its
  configured Cloudflare resources/container image.

The `validate` package script runs TypeScript typechecking followed by
`wrangler deploy --dry-run`.

## Runtime configuration

Keep runtime secrets and bindings in the Cloudflare Worker environment, not in
build variables or committed files. Confirm that the Worker has the bindings
required by `wrangler.jsonc` and that runtime secrets are configured before
enabling production deployments.

## Verification

A successful PR preview build is the Cloudflare validation gate. A successful
production Workers Builds deployment is the deployment gate. Do not treat a
GitHub Actions check as a required status for this Worker.
