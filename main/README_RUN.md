# SCOUT Quick Run

Send the whole `main` folder.

## What the other person should do

### Windows

1. Install Python 3.11 from https://www.python.org/downloads/
2. During install, enable `Add Python to PATH`.
3. Double-click `start.bat`

What `start.bat` does:
- creates `.venv` inside the `main` folder if needed
- installs Python packages from `sentinel_rag/requirements.txt`
- starts the backend on `http://localhost:8008`
- opens the frontend in the browser

### Mac

1. Install Python 3.11
2. Double-click `start.command`

If macOS blocks it the first time:
- right-click `start.command`
- click `Open`

## Important notes

- Share the entire `main` folder, not only `main/site` or only `main/sentinel_rag`.
- The backend must keep running while they use the website.
- The frontend is configured to talk to `http://localhost:8008`.
- Your current `.env.local` already contains the API key, so no extra key setup should be needed.

## If Windows install fails

The most likely problem is `faiss-cpu` failing to install on some Windows machines.

If that happens, the easiest fallback is:
1. install WSL, or
2. run the project on Mac/Linux instead

## Manual fallback

If the launcher scripts do not work, these commands should:

```bash
cd sentinel_rag
python -m venv .venv
```

Windows:

```bash
.venv\Scripts\activate
pip install -r requirements.txt
python api_server.py
```

Mac/Linux:

```bash
source .venv/bin/activate
pip install -r requirements.txt
python3 api_server.py
```

Then open:

```text
site/index.html
```
