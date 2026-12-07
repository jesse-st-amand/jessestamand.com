# jessestamand.com

Source for [jessestamand.com](https://jessestamand.com): essays and research notes on AI safety, consciousness, and AI welfare.

Built with [Quarto](https://quarto.org), stored on GitHub (public edit history), deployed to Cloudflare by GitHub Actions on every push to `main`.

```
_quarto.yml              site settings (title, navbar, footer, theme)
index.qmd                homepage: bio, links, recent posts
posts.qmd                all posts + RSS feeds (posts.xml, posts-<category>.xml)
research.qmd             papers and talks
impressum.qmd            legal notice (German law)
privacy.qmd              privacy notice
404.qmd                  "page not found"
references.bib           shared bibliography for all posts
posts/
  _metadata.yml          settings for every post (author, license, citation)
  _template/             copied by scripts/new_post.py
  YYYY-MM-DD-slug/       one folder per post: index.qmd + its figures
styles/site.scss         fonts and small style tweaks
_includes/               "Edit history" link added to each post
assets/                  favicon
scripts/
  publish_draft.py       export a draft from the Obsidian vault as a post
  new_post.py            start a new draft post in this repo
  crosspost.py           forum-ready Markdown for LessWrong / EA Forum
  check_sizes.py         find oversized files
wrangler.jsonc           Cloudflare settings
.github/workflows/       build + deploy
```

---

## One-time setup

### 1. Tools (in WSL)

- Quarto: download the `.deb` for Linux from <https://quarto.org/docs/get-started/> and run `sudo apt install ./quarto-*-linux-amd64.deb`.
- Git (already installed on most Ubuntu setups).

In WSL this folder is at `/mnt/c/Users/jesse/Documents/Claude/jessestamand.com`. It's small, so working there directly is fine, and it lets Claude edit the same files.

### 2. Fill in the placeholders

```bash
grep -rn "GITHUB_USERNAME\|ORCID_ID\|GOOGLE_SCHOLAR_URL\|TODO" --exclude-dir=.git --exclude=README.md .
```

- `GITHUB_USERNAME`: in `_quarto.yml`, `index.qmd`, `research.qmd`, `_includes/post-history.html`
- `ORCID_ID`: in `index.qmd`, `research.qmd`; also uncomment `orcid:` in `posts/_metadata.yml`
- `GOOGLE_SCHOLAR_URL`: in `index.qmd`, `research.qmd`
- Your bio (`index.qmd`), papers (`research.qmd`), and the bracketed fields in `impressum.qmd`. Review `privacy.qmd`.

Preview locally with `quarto preview` (opens a browser and reloads as you edit).

### 3. GitHub repository

Create a **public**, empty repository named `jessestamand.com` (no README or license), then:

```bash
# Move the deploy workflow into place (Claude can't write into .github/ directly)
mkdir -p .github/workflows && mv setup/deploy.yml .github/workflows/deploy.yml && rmdir setup

git init -b main
git add .
git commit -m "Initial site"
git remote add origin git@github.com:GITHUB_USERNAME/jessestamand.com.git
```

Don't push yet; add the Cloudflare secrets first (step 5) so the first deploy succeeds.

### 4. Cloudflare credentials

- **Account ID:** Cloudflare dashboard → *Workers & Pages* → shown in the right-hand sidebar (or in the URL after `dash.cloudflare.com/`).
- **API token:** *My Profile → API Tokens → Create Token →* template **Edit Cloudflare Workers**.
  - Account resources: your account.
  - Zone resources: *Specific zone → jessestamand.com*.
  - If the first deploy fails at the custom-domain step, edit the token and add *Zone → DNS → Edit* and *Zone → SSL and Certificates → Edit*.

### 5. GitHub secrets

Repository → *Settings → Secrets and variables → Actions → New repository secret*:

- `CLOUDFLARE_API_TOKEN`
- `CLOUDFLARE_ACCOUNT_ID`

### 6. First deploy

```bash
git push -u origin main
```

Watch the *Actions* tab. On the first run Cloudflare creates the DNS record and HTTPS certificate for `jessestamand.com`; the site can take a few minutes to appear. If the deploy reports that the hostname already has a DNS record, delete that record in *DNS → Records* and re-run the workflow.

### 7. Cloudflare settings (dashboard → jessestamand.com)

- **www → bare domain:** *Rules → Redirect Rules →* template *Redirect from WWW to root*. This needs a proxied DNS record for `www` (for example `AAAA www 100::`, proxy on).
- **AI crawlers:** *AI Crawl Control* shows which AI crawlers visit and lets you allow or block each one. Decide on a policy before announcing the site.

### 8. After the first real posts

- **Rogue Scholar:** submit the feed `https://jessestamand.com/posts.xml` at <https://rogue-scholar.org>. Posts are licensed CC BY, as required.
- **ORCID:** add `https://jessestamand.com` to your ORCID record's websites.

---

## Writing a post

### From the Obsidian vault (usual route)

Drafts live in the private vault (`Documents\Claude\research-vault`, folder `06 Drafts`) so they aren't visible in this public repo before they're ready. Export one with:

```bash
pip install pyyaml   # once
python3 scripts/publish_draft.py "/mnt/c/Users/jesse/Documents/Claude/research-vault/06 Drafts/<note>.md"          # hidden draft, for preview
python3 scripts/publish_draft.py "/mnt/c/Users/jesse/Documents/Claude/research-vault/06 Drafts/<note>.md" --final  # ready to push
```

The script converts Obsidian syntax (links, embedded images, callouts, highlights; private `%% comments %%` are dropped), copies images, and writes `post`, `url` and `status` back to the note. Re-running it updates the same post, so edit in the vault and re-export. The full routine is in the vault note *Publishing runbook*.

Keep staged (hidden) drafts out of commits unless you're fine with them being readable on GitHub.

### Directly in this repo

```bash
python3 scripts/new_post.py "Title of the post"
quarto preview
```

1. Write in `posts/<date>-<slug>/index.qmd`. Keep figures in the same folder.
2. Set `description` and `categories` (`ai-safety`, `consciousness`, `ai-welfare`).
3. When ready, delete the `draft: true` line, then commit and push. The site updates in about a minute.
4. Save a snapshot at <https://web.archive.org/save>.
5. Crosspost (optional): `python3 scripts/crosspost.py posts/<date>-<slug>` writes `crosspost/<date>-<slug>.md`. Paste it into the LessWrong or EA Forum Markdown editor; use the forum's crosspost option to mirror it to the other forum. Then add the discussion links under `other-links:` in the post.
6. When Rogue Scholar issues a DOI, uncomment the `citation:` block and add it.

Draft posts (`draft: true`) never appear on the live site. `posts/2026-09-15-example-post/` is a hidden example of the supported formatting; delete it whenever you like.

### Figures

- Prefer `.svg` for diagrams and line plots, `.webp` for photos and dense plots.
- Aim for under ~300 KB per figure and about 1600 px wide at most.
- Put datasets, large PDFs, and videos on Zenodo and link to them.
- `python3 scripts/check_sizes.py` lists anything over 1 MB.

### Posts with code

Code runs on your machine, not on GitHub. Before pushing a post that has code cells, run

```bash
quarto render posts/<date>-<slug>/index.qmd
```

and commit the updated `_freeze/` folder along with the post.

### Revising a published post

- Small fixes: edit and push. Every change is visible in the post's *Edit history* link.
- Substantive changes: set `date-modified:` and add a dated line under `## Revision history {.appendix}`. For major revisions, consider a new version (Zenodo, or Rogue Scholar versioning) and update forum copies by hand.

---

## Moving hosts later

The site is plain static files in `_site/`. To move, point the domain's DNS at the new host and change the deploy step in `.github/workflows/deploy.yml`. URLs, the feed, and DOIs stay the same.
