# Build and publish the handbook

**handbook/** is the source for GitHub Markdown, the searchable website and the PDF. **mkdocs.yml** controls reading order. **scripts/build_handbook.py** draws diagrams and cards, composes the PDF and checks the edition. Only selected generated previews enter the book. Untracked research and raw logs stay out.

## Build locally

From the repository root in an isolated Python environment run the following commands.

```powershell
python -m pip install -r requirements-docs.txt
python scripts/build_handbook.py
python -m mkdocs build --strict
python scripts/check_handbook.py
python -m http.server 8000 --bind 127.0.0.1 --directory build/manual-site
```

Open **http://127.0.0.1:8000/**. Search for PB7, examine a diagram on a narrow screen, open the PDF and check the card pack. Commit the updated downloads and illustrations with the corresponding Markdown. To replace simulated panel images follow [the renderer procedure](development.md).

## GitHub distribution

The documentation workflow builds on the documentation branch and main, and validates pull requests. Download the **growler-manual** Actions artifact for a complete site copy. Extract it and serve its root locally for search. The individual PDF and cards are accessible in the repository without Actions.

When the repository is public and the documentation workflow is on main, select **GitHub Actions** as the Pages source under repository Settings → Pages. Run the workflow on main. Check the deployment URL and search before sharing it. Publish only the manual site. Failed builds leave the previous deployment in place.

## Release checklist

Compare the loaded adapter, protocol, cockpit revision and actual mission archives with [revision notes](revisions.md). Check sample bindings, regenerate changed images, inspect every new PDF page and keep live claims tied to evidence. Keep proposals out of current procedures.
