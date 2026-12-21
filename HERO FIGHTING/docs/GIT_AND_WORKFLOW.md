# Git & Development Workflow Guide (`HERO FIGHTING`)

This workflow keeps `master` deployable at all times and protects unrelated folders in the parent repository.

---

## 1. Critical Repository Layout Warning
The Git repository root is **`D:\Game`**, while the active project lives inside **`D:\Game\HERO FIGHTING\`**.
There is an untracked sibling folder `D:\Game\my-game-kimhietee\` in `D:\Game`.

**Rules to avoid corrupting commits:**
1. Always `cd "D:\Game\HERO FIGHTING"` before running any `git` command.
2. **Never run `git add -A` or `git add .` from `D:\Game`!** Always stage explicit file paths inside `HERO FIGHTING`:
   ```powershell
   git add -- path/to/file1.py path/to/file2.py
   ```
3. Inspect working tree status scoped strictly to `HERO FIGHTING`:
   ```powershell
   git status --short -- .
   ```

---

## 2. Branch Naming & Conventional Commits
Never build large features directly on `master`. Cut a focused branch from `master` (or `v1.0-baseline`):

- `feat/<short-name>` — New heroes, Campaign levels, summon abilities, UI features (e.g., `feat/summoner-hero`).
- `fix/<short-name>` — Bug fixes, physics/LAN sync patches (e.g., `fix/lan-p2-chthulu-fx`).
- `refactor/<short-name>` — Code cleanup without behavior changes.
- `docs/<short-name>` — Documentation updates only.
- `test/<short-name>` — Verification tests only.

Use Conventional Commit subjects so `git log --oneline` stays readable:
```text
feat(heroes): add Necromancer summoner hero using SummonManager
fix(platforms): prevent edge bounce jitter on moving pass-through platforms
docs(roadmap): mark Campaign Level 3 complete
```

---

## 3. Pre-Merge Verification Checklist
Before merging any feature branch into `master`:
1. Check `git status --short -- .` — verify no stray scratch files or debug prints remain.
2. Review your diff (`git diff master...HEAD -- .`).
3. Run headless verification from `D:\Game\HERO FIGHTING`:
   ```powershell
   $env:SDL_VIDEODRIVER='dummy'
   $env:SDL_AUDIODRIVER='dummy'
   python "D:\Game\HERO FIGHTING\tests\test_v1_baseline.py"
   ```
   Confirm exit code `0` (`OK`).
4. Playtest manually in a live window when changing visuals, audio, timing, or LAN multiplayer.

---

## 4. Merging & Tagging Releases
Merge completed feature branches with `--no-ff` so milestone history stays clear:
```powershell
git checkout master
git merge --no-ff feat/your-branch -m "Merge branch 'feat/your-branch' into master"
git tag -a v1.1-summoner -m "Add Summoner hero built on SummonManager"
git push origin master v1.1-summoner
```

---

## 5. Safe Rollback Recipes
Because annotated baselines (`v0.9-pre-baseline`, `v1.0-baseline`) are tagged cleanly:

- **Inspect an older baseline temporarily:**
  ```powershell
  git checkout v1.0-baseline
  ```
- **Start a clean recovery branch from `v1.0-baseline`:**
  ```powershell
  git switch -c fix/recovery-from-v1 v1.0-baseline
  ```
- **Reset local `master` back to `v1.0-baseline` (only if not yet pushed or agreed with collaborators):**
  ```powershell
  git checkout master
  git reset --hard v1.0-baseline
  ```

---

## 6. Hybrid Workflow: Main Chat vs Standalone Sidebar Chats
- **Main Manager Chat (this pattern)**: Best for coordinating cross-cutting baseline refactors, architecture docs, or delegating parallel work inside one repo milestone (e.g., updating multiple hero files in parallel subagents under one unified verification gate).
- **Standalone Sidebar Chats**: Open one dedicated chat per independent upcoming milestone listed in [`PROJECT_ROADMAP.md`](../PROJECT_ROADMAP.md) (e.g., Summoner Hero, Campaign Level 3+, LAN P2 Sync) so each chat stays lightweight, reads only its relevant files, works on its own `feat/...` branch, and verifies with `tests/test_v1_baseline.py` before merging into `master`.
