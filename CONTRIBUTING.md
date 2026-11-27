# Git workflow

## One-time setup (each person)
```bash
git clone https://github.com/<your-org>/mseto.git
cd mseto
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -q                          # should be green
streamlit run app/streamlit_app.py
```

## One branch per task (not one per person)
Short task branches merge cleanly. A month-old personal branch becomes a painful merge at the end.

```bash
git checkout main && git pull
git checkout -b o2-diaas           # <task-id>-<short-name>
# ...work, commit often...
git add -A && git commit -m "O2: estimate_diaas + test"
git push -u origin o2-diaas
```
Then open a Pull Request into `main` on GitHub. The PR template asks for the task's "done" output.

## Rules
1. **Never push directly to `main`.** Turn on branch protection: Settings → Branches → require a PR and passing status checks.
2. **CI must be green.** GitHub Actions runs `pytest` on every push. Red means it doesn't merge.
3. **One teammate reviews** each PR. A 5-minute look is enough; the tests do the heavy checking.
4. **Merge whenever a task is done and green.** Don't wait for meetups. Meetups are for integration testing and demos, not for the first merge of a week's work.
5. **Before opening a PR, update from main:** `git pull origin main` while on your branch, fix any conflicts, then run `pytest` again.
6. **Contract files** (`mseto/schema.py`, `data/README.md` columns, template keys) change only in their own small PR, after a message in the group chat.
7. **Never commit secrets** (API keys go in `.env` or `.streamlit/secrets.toml`, both git-ignored) or raw downloads (`data/raw/`).

## Resolving a merge conflict
```bash
git pull origin main               # Git marks conflicts with <<<<<<< ======= >>>>>>>
# edit the files and keep the right lines
git add <file> && git commit
pytest -q
```
Because each workstream owns different files, conflicts should be rare. If you hit one in someone else's file, ask them.
