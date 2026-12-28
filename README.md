# Everything Downloader
```
EverythingDownloader/
├── .gitignore
├── CLAUDE.md
├── package.json
├── scripts/
│   └── smoke-test.sh
├── backend/
│   ├── .python-version
│   ├── pyproject.toml
│   └── src/api/
│       ├── .env.example
│       ├── __init__.py
│       ├── main.py
│       └── app/
│           ├── api/
│           │   ├── router.py
│           │   └── routes/
│           │       ├── downloads.py
│           │       └── health.py
│           ├── core/
│           │   ├── config.py
│           │   └── exceptions.py
│           ├── dependencies/
│           │   └── __init__.py
│           ├── extraction/
│           │   ├── __init__.py
│           │   ├── base.py
│           │   ├── errors.py
│           │   ├── http.py
│           │   ├── _json_search.py
│           │   ├── models.py
│           │   ├── orchestrator.py
│           │   ├── platforms/
│           │   │   ├── __init__.py
│           │   │   ├── instagram/
│           │   │   │   ├── __init__.py
│           │   │   │   ├── extractor.py
│           │   │   │   └── strategies/
│           │   │   │       ├── __init__.py
│           │   │   │       ├── open_graph.py
│           │   │   │       └── web_json.py
│           │   │   └── tiktok/
│           │   │       ├── __init__.py
│           │   │       ├── extractor.py
│           │   │       └── strategies/
│           │   │           ├── __init__.py
│           │   │           └── web_json.py
│           │   └── strategies/
│           │       ├── __init__.py
│           │       └── yt_dlp.py
│           ├── schemas/
│           │   └── download.py
│           └── services/
│               ├── download_service.py
│               └── stream_service.py
└── frontend/
    ├── .env.local.example
    ├── .gitignore
    ├── next.config.ts
    ├── package.json
    ├── postcss.config.mjs
    ├── tsconfig.json
    ├── app/
    │   ├── globals.css
    │   ├── layout.tsx
    │   └── page.tsx
    ├── components/
    │   ├── error-banner.tsx
    │   ├── result-card.tsx
    │   └── url-form.tsx
    └── lib/
        ├── api.ts
        ├── filename.ts
        └── types.ts
```
