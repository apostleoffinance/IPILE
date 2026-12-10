# IPÌLẸ̀ frontend on Cloudflare Workers

Cloudflare Workers Builds is the supported frontend build and deployment system. GitHub Actions is not used for frontend deployment.

The Next.js 15 / React 19 application is adapted for Workers through OpenNext. The API runs on Render and the database is Neon PostgreSQL. Same-origin `/api/v1/*` requests are forwarded by the Next.js route handler to the configured backend origin.

## Local setup

Run from `frontend/`:

```bash
npm ci
npm run cf:install
npm run typecheck
npm test
npm run cf:build:staging
npx wrangler dev --config=wrangler.staging.jsonc
```

`cf:install` installs OpenNext for Cloudflare and Wrangler without modifying the normal application dependency manifest or lockfile.

## Worker configuration

The repository contains two independent Wrangler configurations:

| Worker | Wrangler config | Purpose |
|---|---|---|
| `ipile-web` | `wrangler.jsonc` | Production |
| `ipile-web-staging` | `wrangler.staging.jsonc` | Staging |

Do not change the production Worker name or its configuration as part of staging work.

Set `BACKEND_URL` as a runtime variable/secret in each Worker. Staging must point to `https://ipile-staging-api-v2.onrender.com`; production must point to `https://ipile-bmfz.onrender.com`. Keep database URLs, session signing keys, billing webhook secrets, and other backend secrets exclusively in the backend environment.

## Cloudflare Workers Builds settings

Workers Builds settings are stored in Cloudflare, not in Wrangler configuration files. The Cloudflare dashboard is the source of truth for repository connection, production branch, preview triggers, build/deploy/preview commands, root directory, and build-time variables.

### `ipile-web-staging`

Configure the connected repository as `apostleoffinance/IPILE`.

- Production branch: `main`
- Root directory: `frontend`
- Build command: `npm run cf:install && npm run cf:build:staging`
- Deploy command: `npm run cf:deploy:staging`
- Preview builds: enable only if branch previews are wanted.
- For the legacy preview model, use a staging-only preview deploy command and never point it at the production Wrangler config.
- If the Worker has been switched to the current Worker Previews model, use `npx wrangler preview --config=wrangler.staging.jsonc` as the Preview command. The OpenNext build command runs first.

The staging Worker must remain separate from production. Its production branch deployment updates only `ipile-web-staging`. A pull-request preview must not deploy `ipile-web`.

### `ipile-web`

- Production branch: `main`
- Root directory: `frontend`
- Build command: `npm run cf:install && npm run cf:build:production`
- Deploy command: `npm run cf:deploy:production`
- Preview builds: disabled unless production-isolated previews are deliberately configured and tested.

Do not configure the production Worker to use `wrangler.staging.jsonc`, and do not configure the staging Worker to use `wrangler.jsonc`.

## Release validation

Before treating a staging build as successful:

1. Confirm the Cloudflare build identifies the intended branch and commit.
2. Confirm the OpenNext build completes.
3. Confirm the deployment targets `ipile-web-staging`, not `ipile-web`.
4. Check the staging homepage and same-origin API health proxy.
5. Verify login, logout, session cookies, authenticated `/api/v1/auth/me`, household onboarding, representative read/write workflows, and statement upload/import.
6. Confirm browser console/network logs have no hydration, asset, CORS, or cookie errors.

Production deployment remains a separate, deliberate release action. Do not run production database migrations or seed data as part of a frontend deployment.


## Reproducing a Workers Builds failure locally

Run the same build command configured for the target Worker from the `frontend/` root:

- Staging: `npm run cf:install && npm run cf:build:staging`
- Production: `npm run cf:install && npm run cf:build:production`

Then run the matching Wrangler deploy dry run. A failed Cloudflare check is a build/deploy integration result, not evidence that a GitHub Actions workflow failed. Open the exact build record from the check's Details link in Cloudflare and inspect the failing command and build log before changing application code or Worker settings. The GitHub check summary alone contains the build ID but not the underlying error output.
