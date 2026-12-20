# GitHub submission (user-owned account, separate from local processing)
Only run if you want to create a new private repository and have Git and GitHub CLI installed. Run in this project folder:
```powershell
gh auth login
git init -b main
git add .
git status
git commit -m "L&T smog early-warning capstone"
gh repo create urban-smog-early-warning-poonam-lonkar --private --source=. --remote=origin --push
gh repo view --web
```
If your existing repository already has a remote or project files, do not use repo create; inspect git status/origin first and push to the appropriate repository after review. The video is included as a compressed MP4 (<100 MB); use its actual GitHub file link or the portal's upload option and grant the reviewer access. Git ignores raw/processed data and model binaries per PRD. Do not fabricate weekly commit history. Before portal submission verify fresh clone and reviewer access.
