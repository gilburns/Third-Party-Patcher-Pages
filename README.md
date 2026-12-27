# Third-Party-Patcher-Pages

Source for the [Third Party Patcher](https://github.com/gilburns/Third-Party-Patcher) landing page, published via GitHub Pages at [thirdpartypatcher.org](https://thirdpartypatcher.org).

Plain static HTML/CSS/JS — no build step. Edit `index.html` and `assets/css/style.css`, then push to `main` to deploy.

Screenshots in `assets/img/` are sourced from the [project wiki](https://github.com/gilburns/Third-Party-Patcher/wiki).

## Version 2 preview (`v2/`)

`v2/` is a self-contained preview of the version 2 site, linked from the banner on the current page. It has its own copy of the CSS, JS and images, and uses only relative links, so its contents can later be moved to the repository root to replace the version 1 page.

- `v2/index.html` is the hand-written landing page. Screenshots still to be captured are drawn as dashed placeholders that name the file to add.
- `v2/docs/` is generated from the project wiki. Don't edit it by hand: edit the wiki and rebuild.

```bash
python3 -m venv .venv
.venv/bin/pip install markdown-it-py mdit-py-plugins linkify-it-py
.venv/bin/python tools/build_v2_docs.py            # wiki at ../Third-Party-Patcher.wiki
.venv/bin/python tools/build_v2_docs.py /path/to/Third-Party-Patcher.wiki
```

The build copies the screenshots the wiki uses into `v2/assets/img/screenshots/` only when a file of that name isn't already there, so v2 screenshots you drop in directly are never overwritten. It draws a placeholder for any image it can't find in either place, and lists placeholders and broken links when it finishes. Pages in `v2/docs/` are rewritten on every build, so changes to them belong in the wiki.
