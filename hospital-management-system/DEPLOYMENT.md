# CarePoint HMS deployment notes

## Current architecture

- Frontend: `index.html`
- API: FastAPI in `backend/app/main.py`
- Database: PostgreSQL on Neon
- Vercel entry point: `api/index.py`
- Vercel routing: `vercel.json`

Deploy from the `hospital-management-system` folder, not the repository's top level.

## Private environment variables

Add these in the hosting provider's project settings. Do not commit them to GitHub or send them in chat.

| Variable | Required value |
|---|---|
| `DATABASE_URL` | Neon PostgreSQL connection string; use the pooled connection string and require SSL |
| `JWT_SECRET_KEY` | A newly generated random secret with at least 32 bytes |
| `BOOTSTRAP_ADMIN_USERNAME` | A new private username for the first Super Admin |
| `BOOTSTRAP_ADMIN_PASSWORD` | A unique password of at least 12 characters |
| `BOOTSTRAP_ADMIN_NAME` | Name shown for the first Super Admin |
| `TOKEN_TTL_HOURS` | Optional; defaults to 8 |
| `CORS_ORIGINS` | Optional; leave unset for same-origin hosting, or set only the exact approved origin |

The first Super Admin is created automatically when the API starts and these bootstrap variables are present. Later deployments will not reset that account's password.

## Deploy steps

1. Import this GitHub repository into Vercel.
2. Set **Root Directory** to `hospital-management-system`.
3. Keep the included `vercel.json` routing configuration.
4. Add the private environment variables above.
5. Deploy, then check `/health` for the API/database connection.
6. Sign in using the bootstrap Super Admin username and password, then create staff accounts from the administrator interface.

## Important

- GitHub Pages is only a static preview; it cannot run this FastAPI/PostgreSQL backend.
- Do not use the site for real patient information until deployment, database persistence, authorization, backups, privacy controls, and a professional security review have all been verified.
- Use synthetic test records during development and testing.
