# Jarcode Press

Jarcode Press is a Python static site generator for Markdown blogs and learning series. Configure your site in YAML and customize its Jinja templates. The generated site is plain HTML, CSS, and JavaScript.

[See a live example](https://rachmat.jarcode.workers.dev).

The starter includes example articles, one draft series post, and a sample About page. Replace these with your own content when you are ready.

## 1. Quick start

Use Python 3.10–3.14. The commands below select Python 3.14 explicitly.

**Python 3.15 on Windows.** The pinned `PyYAML==6.0.3` release has no CPython 3.15 wheel. Installation falls back to a source build, which can fail when Microsoft C++ Build Tools are missing. Use Python 3.14 for the prebuilt wheel. [PyYAML 6.0.3 release files](https://pypi.org/project/PyYAML/6.0.3/#files)

Clone the repository:

```bash
git clone https://github.com/rachmatfebrianto/jarcode-press.git
cd jarcode-press
```

**Windows PowerShell**

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe build.py
.\.venv\Scripts\python.exe -m http.server 8000 --bind 127.0.0.1 --directory dist
```

**Linux or macOS**

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python build.py
python -m http.server 8000 --bind 127.0.0.1 --directory dist
```

Open [the sample site](http://127.0.0.1:8000/) in your browser. Press Ctrl+C to stop the server. For the commands below, activate the virtual environment or use its Python executable as shown above.

Edit `site.yaml` to set your site name, tagline, and public URL. Add Markdown posts under `content/articles/` and run the build again to see your changes.

## Screenshots

### Home

![Jarcode Press Home showing topic categories, a category filter, and recent posts](docs/screenshots/home.png)

### Articles

![Jarcode Press Articles showing content filters, two learning series, and standalone blog posts](docs/screenshots/articles.png)

## 2. Daily writing workflow

1. Copy `examples/article.md` or `examples/series-article.md` into `content/articles/` (prefer the matching category/series directory).
2. Set the metadata. Keep `published: false` while writing.
3. Preview with:

```bash
python build.py --preview
python -m http.server 8000 --bind 127.0.0.1 --directory preview
```

Open http://127.0.0.1:8000/ and stop the server with Ctrl+C when done. The local preview shows draft posts and their series directories. Never deploy `preview/`.

While the server runs, rebuild with `python build.py --preview` in a second terminal and refresh the browser.

4. When ready, set `published: true` and set the date to the intended publication date. Build and inspect production:

```bash
python build.py
python -m http.server 8000 --bind 127.0.0.1 --directory dist
```

5. Upload the generated files inside your local `dist/` folder to the existing assets location on the connected GitHub branch. Keep the same folder structure. If you deleted a post or changed its slug, remove the old HTML file from GitHub too.

To put the files somewhere else, pass a dedicated output directory:

```powershell
python build.py --output "C:\Sites\my-site\dist"
python build.py --preview --output "C:\Sites\local-preview"
```

Use an empty folder for the first custom build. Subsequent builds can replace that output using the manifest saved next to the folder. Upload the files inside the output folder to GitHub.

For a Cloudflare repository that serves files directly from its root, use:

```powershell
python build.py --deploy-dir "C:\Sites\my-site-deploy"
```

This puts `index.html`, `articles/`, and the other public files in the repository root and sets Wrangler's assets directory to `.`. Commit the generated files, `wrangler.jsonc`, and `.assetsignore` from that repository. The local manifest lets later builds remove stale generated files.

## 3. Cloudflare Workers Builds

Cloudflare Workers Builds picks up changes on the connected GitHub branch and deploys the uploaded site files. Leave the build command blank for the prebuilt files and use the default Cloudflare deploy command, `npx wrangler deploy`. [Cloudflare Workers Builds configuration](https://developers.cloudflare.com/workers/ci-cd/builds/configuration/)

Keep the assets path on the connected Worker pointed at the folder where you upload the files. The `wrangler.jsonc` in this project uses `./dist` when the GitHub repository contains a `dist/` folder. Set `site.url` in `site.yaml` to your actual public URL before deploying.

## 4. Project layout

```text
site.yaml                   # Website settings, categories, series, navigation
content/
  pages/about.md             # Edit your About page here
  articles/                  # All article Markdown files
    applied-ai/local-ai-basics/
    systems-infrastructure/
    python/python-essentials/
examples/                    # Copy-ready starter Markdown files (not deployed)
templates/                   # Jinja2 HTML templates
assets/                      # CSS, JavaScript, and bundled PrismJS
build.py                     # Static generator + validation
requirements.txt
package.json
wrangler.jsonc
dist/                        # Production files to upload to GitHub
preview/                     # Local draft output ignored by Git
```

## 5. Metadata and writing conventions

Required article fields: `title`, `slug`, `author`, `date` (YYYY-MM-DD), `published` (boolean), `category`, `description`. Optional: `topic`, `tags`, `updated`. A series article additionally requires `series` and positive integer `lesson`. Register a series in `site.yaml` before using it. Slugs are lowercase letters, digits and hyphens; article slugs must be globally unique. Keep the slug stable to avoid breaking URLs. Markdown filenames/directories do not control URLs or classification. `title` generates the H1; use `##` and `###` inside the body for the sidebar. Fenced code blocks should specify the language (`bash`, `python`, `java`, `sql`, `text`, etc.). Tables, lists, links, images, inline code and emphasis are supported. Local images may be referenced relative to the Markdown file and are copied only for included content. Raw HTML is escaped. Use ordinary Markdown blockquotes for notes; specialized alert callouts, search and RSS are not implemented in this first kit. Reading time is calculated at 200 words/minute (including visible code and table text).

Static pages require `title`, `slug`, `type: page`, `published`, and `description`; optional `show_title: false` visually hides the title. About uses a special compact template treatment: the `My Interests` list uses bold interest names followed by descriptions, and the closing sentence is italic. Add new static Markdown pages under `content/pages/`; add their navigation entry to `site.yaml` with `path: your-slug.html`, `enabled: true` when ready. A navigation entry whose page is not included in the build is omitted.

## 6. Configuration

- Set `site.github_url` or `site.linkedin_url` to your profile URL to show the corresponding icon in the site header.
- Define each category with a name, unique slug and sort order. Update affected article and series metadata when renaming the category.
- Define each series with a name, globally unique slug, category and description. The series directory is built at `articles/series/<slug>.html`. Set `total_lessons` to show a planned-post label at the end of a series.
- Set `icon` on a series to choose its Articles page icon. Choose a name from [templates/icons.html](templates/icons.html), such as `cpu`, `cloud`, `git-branch`, `shield`, or `neural-net`. Without an override, the series uses its category icon.
- Home displays the configured categories and their descriptions. Categories listed in Articles link to their catalog entries.
- Home shows up to 10 recent published posts across all categories. Readers can filter the list by category. Set `home.recent_posts.limit` to a number from 1 to 10, or set `home.recent_posts.category` to a category slug to select it by default.
- The production build excludes drafts and hides empty series by default. The preview includes drafts, labels them in series directories, and sets `noindex`. Serve the preview only locally.

## 7. Included articles and design

The Articles page lists learning series first, followed by standalone articles. Each series directory lists posts in order, with separate counts for published and draft posts. The article sidebar links to posts and headings within the current series.

The site includes Cognitive Blue and Graphite Blue themes, a scroll-following article sidebar, code highlighting and copy controls, responsive layouts, and reading progress. The footer is left-aligned, copyright year is generated and updated client-side, and the domain is configurable. The wordmark uses Space Grotesk if installed, with local fallback fonts. Replace `assets/social-preview.png` with your own 1200 × 630 sharing card to customize link previews.

The production build includes a sitemap, a sitemap reference in `robots.txt`, a default social sharing image, and a custom `404.html` page. Upload the new files with the rest of the build. Wrangler is configured to serve the custom 404 for missing routes.

## 8. Checks

```bash
python build.py
python build.py --preview
python -m unittest discover -s tests
```

Builds reject invalid required metadata, unknown categories, unregistered series, duplicate slugs or lesson numbers, and broken local resource/anchor links. The production directory is regenerated after validation so previously published files do not remain when unpublished. Review generated files and ensure the correct Cloudflare account and domain before deployment.

## License

Jarcode Press is available under the [MIT License](LICENSE). The bundled Prism code retains its [own MIT license and copyright notice](assets/vendor/PRISM-LICENSE.txt).
