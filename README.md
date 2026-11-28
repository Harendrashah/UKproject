# TB Filing (backend + frontend)

## Backend (Django + DRF) — terminal 1
    python3 -m venv venv && source venv/bin/activate
    pip install django djangorestframework
    python manage.py migrate
    python manage.py seed_chart
    python manage.py test          # 94 tests
    python manage.py runserver     # http://127.0.0.1:8000

## Frontend (Nuxt 3) — terminal 2
    cd frontend
    npm install
    npm run dev                    # http://localhost:3000
Nuxt forwards /api/* to the backend on port 8000, so no CORS setup is needed.
If `npm run dev` misbehaves, use:  npm run build && node .output/server/index.mjs

## What is in it
- `filing/`   company filing: trial balance -> tax bridge -> capital allowances -> corporation tax
- `personal/` personal tax (SA100): taxpayers, tax years, income entry, income tax calculation (2023-24 to 2025-26)
- `frontend/` Nuxt app: Companies and Individuals

After pulling a new slice, always run `python manage.py migrate` (new tables).

## Slice 7 (personal: self-employment, NIC, student loan, payments on account, CSV export)
Run `python manage.py migrate` once (new migration personal/0002). Keep the Vite pin (6.3.5) in frontend/package.json.
# UKproject
