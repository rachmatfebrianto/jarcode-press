"""Build a static site from UTF-8 Markdown and YAML. No network required."""

import argparse
import datetime as dt
import json
import math
import os
import re
import shutil
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET

import yaml
from bs4 import BeautifulSoup
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parent
MD = MarkdownIt('commonmark', {'html': False}).enable('table').enable('strikethrough')
ENV = Environment(
    loader=FileSystemLoader(ROOT / 'templates'),
    autoescape=select_autoescape(['html']),
    undefined=StrictUndefined,
)
SLUG = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*\Z')

ABOUT_SIGNATURE = 'Stay curious. Keep learning. Keep building.'


def require(condition, message):
    """Raise a readable validation error when a build requirement fails."""
    if not condition:
        raise ValueError(message)


def slug(value):
    """Validate a URL slug and return it as supplied."""
    require(isinstance(value, str) and SLUG.fullmatch(value), f'Invalid slug: {value!r}')
    return value


def load_markdown(path):
    """Read a Markdown file and return its validated YAML metadata and body."""
    raw = path.read_text(encoding='utf-8-sig')
    front_matter = re.match(r'^---\s*\n(.*?)\n---\s*\n(.*)$', raw, re.S)
    require(front_matter, f'{path}: missing YAML front matter')
    metadata = yaml.safe_load(front_matter[1])
    require(isinstance(metadata, dict), f'{path}: metadata must be a mapping')
    for key in ('title', 'slug', 'description'):
        require(
            isinstance(metadata.get(key), str) and metadata[key].strip(),
            f'{path}: missing {key}',
        )
    slug(metadata['slug'])
    require(type(metadata.get('published')) is bool, f'{path}: published must be true or false')
    body = front_matter[2]
    require(body.strip(), f'{path}: empty body')
    return metadata, body


def style_about_page(soup):
    """Apply the About page layout to the rendered markup in place."""
    first_paragraph = soup.find('p')
    if first_paragraph:
        first_paragraph['class'] = 'about-greeting'

    interests_heading = next(
        (heading for heading in soup.find_all('h2') if heading.get_text() == 'My Interests'),
        None,
    )
    interests = interests_heading.find_next_sibling() if interests_heading else None
    if interests and interests.name == 'ul':
        interests['class'] = 'about-interests'
        icon = ENV.get_template('icons.html').module.icon
        for item in interests.find_all('li', recursive=False):
            label = item.find('strong')
            if not label:
                continue

            name = label.get_text()
            description = item.get_text().split(name, 1)[1].lstrip(' —:-\n')
            item.clear()
            item.append(BeautifulSoup(str(icon(name)), 'html.parser'))

            detail = soup.new_tag('div')
            title = soup.new_tag('h3')
            title.string = name
            detail.append(title)
            paragraph = soup.new_tag('p')
            paragraph.string = description
            detail.append(paragraph)
            item.append(detail)

    # Keep the closing signature outside the section above it.
    for heading in soup.find_all('h2'):
        section = soup.new_tag('section')
        heading.insert_before(section)
        section.append(heading.extract())
        while section.next_sibling:
            sibling = section.next_sibling
            sibling_type = getattr(sibling, 'name', None)
            if sibling_type in ('h2', 'section'):
                break
            if (
                sibling_type == 'p'
                and sibling.find('em', recursive=False)
                and sibling.get_text().strip() == ABOUT_SIGNATURE
            ):
                break
            section.append(sibling.extract())

    for paragraph in soup.find_all('p'):
        if paragraph.get_text().strip() == ABOUT_SIGNATURE:
            paragraph['class'] = 'about-signature'


def render_body(body, path, output, target, about=False):
    """Render Markdown, copy local images, and return HTML, headings, and word count."""
    soup = BeautifulSoup(MD.render(body), 'html.parser')
    headings = []
    used_ids = set()
    current_section = None

    for heading in soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6']):
        require(heading.name != 'h1', f'{path}: use H2 or lower in article body')
        if heading.name not in ('h2', 'h3'):
            continue

        text = heading.get_text()
        base_id = re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-') or 'section'
        heading_id = base_id
        suffix = 2
        while heading_id in used_ids:
            heading_id = f'{base_id}-{suffix}'
            suffix += 1

        used_ids.add(heading_id)
        heading['id'] = heading_id
        entry = dict(id=heading_id, text=text, children=[])
        if heading.name == 'h2':
            headings.append(entry)
            current_section = entry
        elif current_section is None:
            headings.append(entry)
        else:
            current_section['children'].append(entry)

    for table in soup.find_all('table'):
        table.wrap(soup.new_tag('div', attrs={'class': 'tablewrap'}))
    for code in soup.select('pre code'):
        classes = code.get('class', [])
        code['class'] = [
            'language-plaintext' if name == 'language-text' else name for name in classes
        ] or ['language-plaintext']

    # Only copy images referenced by content included in this build.
    content_root = ROOT / 'content'
    for image in soup.find_all('img'):
        src = image.get('src', '')
        url = urlsplit(src)
        if url.scheme or url.netloc:
            continue

        image_source = (path.parent / unquote(url.path)).resolve()
        require(
            image_source.is_relative_to(content_root) and image_source.is_file(),
            f'{path}: invalid image {src}',
        )
        require(
            image_source.suffix.lower() in {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.avif'},
            f'{path}: unsupported image {src}',
        )
        image_path = Path('media') / image_source.relative_to(content_root)
        destination = output / image_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(image_source, destination)
        image['src'] = os.path.relpath(image_path, Path(target).parent).replace(os.sep, '/')
        image['loading'] = 'lazy'

    if about:
        style_about_page(soup)
    word_count = len(re.findall(r'\S+', soup.get_text(' ', strip=True)))
    return str(soup), headings, word_count


def validate_links(output):
    """Check generated pages for duplicate IDs, missing local files, and invalid anchors."""
    root = output.resolve()
    page_ids = {}
    local_targets = {}
    anchors = []

    for page in root.rglob('*.html'):
        soup = BeautifulSoup(page.read_text(encoding='utf-8'), 'html.parser')
        ids = [element['id'] for element in soup.select('[id]')]
        page_ids[page] = set(ids)
        require(len(ids) == len(page_ids[page]), f'{page}: duplicate IDs')

        for element in soup.select('a[href],script[src],link[href],img[src]'):
            url = urlsplit(element.get('href', element.get('src', '')))
            if url.scheme or url.netloc:
                continue
            target = page
            if url.path:
                path = unquote(url.path)
                key = (root, path.lstrip('/')) if path.startswith('/') else (page.parent, path)
                target = local_targets.get(key)
                if target is None:
                    target = (key[0] / key[1]).resolve()
                    require(target.is_relative_to(root), f'{page}: link escapes output')
                    if target.is_dir():
                        target = target / 'index.html'
                    require(target.is_file(), f'{page.relative_to(root)}: broken link {url.geturl()}')
                    local_targets[key] = target
            if url.fragment and target.suffix == '.html':
                anchors.append((page, target, url))

    for page, target, url in anchors:
        require(unquote(url.fragment) in page_ids.get(target, ()), f'{page}: broken anchor {url.geturl()}')

def output_entries(directory):
    """List output paths in sorted order and reject links or junctions."""
    entries = []
    for path in directory.rglob('*'):
        require(path.resolve() == path, f'Output contains a link or junction: {path}')
        entries.append(path.relative_to(directory).as_posix())
    return sorted(entries)


def read_wrangler_config(path):
    """Read Wrangler JSONC, accepting comments and trailing commas."""
    # Match strings first so URLs and comment-like text inside them are preserved.
    tokens = r'"(?:[^"\\]|\\.)*"|//[^\r\n]*|/\*[\s\S]*?\*/'
    text = re.sub(tokens, lambda match: match[0] if match[0].startswith('"') else ' ',
                  path.read_text(encoding='utf-8-sig'))
    text = re.sub(r'"(?:[^"\\]|\\.)*"|,(?=\s*[]}])',
                  lambda match: '' if match[0] == ',' else match[0], text)
    return json.loads(text)


def deploy_to_root(out, target, staging):
    """Install a staged build in a repository root while protecting unrelated files."""
    manifest_name = '.site-build-output.json'
    config_names = {'wrangler.jsonc', 'package.json', '.assetsignore', '.gitignore', manifest_name}
    manifest = target / manifest_name
    current = set(output_entries(out))
    previous = set()
    if manifest.exists():
        require(manifest.is_file() and manifest.resolve() == manifest, f'Invalid deployment manifest: {manifest}')
        entries = json.loads(manifest.read_text(encoding='utf-8'))
        require(isinstance(entries, list) and all(
            isinstance(entry, str) and entry and not any(part in ('', '.', '..') for part in entry.split('/'))
            and not entry.startswith('.') and not any(char in entry for char in '\\:') for entry in entries
        ), f'Invalid deployment manifest: {manifest}')
        previous = set(entries)
    require(not (config_names & (current | previous)), 'Site output conflicts with deployment configuration')

    site_roots = {entry.split('/')[0] for entry in current | previous}
    for name in sorted(site_roots):
        path = target / name
        require(path.resolve() == path, f'Deployment path cannot use a link or junction: {path}')
        if not path.exists():
            continue
        existing = {name}
        if path.is_dir():
            existing.update(f'{name}/{entry}' for entry in output_entries(path))
        if manifest.exists():
            require(existing <= previous, f'Deployment would replace files outside the previous build: {path}')
        else:
            matches = existing <= current and all(
                (out / entry).is_dir() if (target / entry).is_dir() else
                (out / entry).is_file() and (out / entry).read_bytes() == (target / entry).read_bytes()
                for entry in existing
            )
            require(matches, f'Deployment would replace existing files without a build manifest: {path}')

    for name in config_names:
        path = target / name
        require(path.resolve() == path and (not path.exists() or path.is_file()),
                f'Deployment configuration must be a regular file: {path}')
    wrangler = target / 'wrangler.jsonc'
    config = read_wrangler_config(wrangler if wrangler.exists() else ROOT / wrangler.name)
    assets = config['assets']
    if not wrangler.exists() or assets.get('directory') != '.' or assets.get('not_found_handling') != '404-page':
        assets.update(directory='.', not_found_handling='404-page')
        (out / wrangler.name).write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8')
    if not (target / 'package.json').exists():
        shutil.copy2(ROOT / 'package.json', out / 'package.json')

    ignore_rules = {
        '.assetsignore': ('/wrangler.jsonc', '/package.json', '/package-lock.json', '/.gitignore',
                          '/.assetsignore', '/.git/', '/node_modules/', '/.wrangler/',
                          '/.env', '/.env.*', '/' + manifest_name),
        '.gitignore': ('/node_modules/', '/.wrangler/', '/.env', '/.env.*', '/' + manifest_name),
    }
    for name, rules in ignore_rules.items():
        path = target / name
        text = path.read_text(encoding='utf-8-sig') if path.exists() else ''
        missing = [rule for rule in rules if rule not in text.splitlines()]
        if missing:
            combined = '\n'.join(filter(None, (text.rstrip(), *missing))) + '\n'
            (out / name).write_text(combined, encoding='utf-8')
    (out / manifest_name).write_text(json.dumps(sorted(current), indent=2) + '\n', encoding='utf-8')

    backup = staging / 'previous'
    backup.mkdir()
    target.mkdir(exist_ok=True)
    staged_names = {path.name for path in out.iterdir()}
    moved = []
    installed = []
    try:
        for name in sorted(site_roots | staged_names):
            path = target / name
            if path.exists():
                path.rename(backup / name)
                moved.append(name)
            if name in staged_names:
                (out / name).rename(path)
                installed.append(name)
    except (OSError, KeyboardInterrupt):
        for name in reversed(installed):
            (target / name).rename(out / name)
        for name in reversed(moved):
            (backup / name).rename(target / name)
        raise


def load_content(categories, series):
    """Load articles and static pages and validate their metadata and output paths."""
    articles = []
    pages = []
    used_paths = {'index.html', 'articles/index.html', '404.html'}
    used_lessons = set()
    content_root = ROOT / 'content'

    for source in sorted(content_root.rglob('*.md')):
        item, body = load_markdown(source)
        item.update(source=source, body=body)

        if source.is_relative_to(content_root / 'pages'):
            require(item.get('type') == 'page', f'{source}: type must be page')
            item['path'] = f"{item['slug']}.html"
            item.setdefault('show_title', True)
            pages.append(item)
        else:
            require(source.is_relative_to(content_root / 'articles'), f'{source}: unexpected Markdown directory')
            require(item.get('category') in categories, f'{source}: unknown category')
            require(isinstance(item.get('author'), str) and item['author'].strip(), f'{source}: author required')

            item['date'] = str(item.get('date', ''))
            require(re.fullmatch(r'\d{4}-\d{2}-\d{2}', item['date']), f'{source}: invalid date')
            published_date = dt.date.fromisoformat(item['date'])
            item['short_date'] = f'{published_date:%b} {published_date.day}, {published_date.year}'
            item['long_date'] = f'{published_date:%B} {published_date.day}, {published_date.year}'
            item['category_slug'] = categories[item['category']]['slug']
            item.setdefault('series', None)
            item['series_slug'] = None

            if item['series']:
                series_key = (item['category'], item['series'])
                require(series_key in series, f'{source}: series not defined in site.yaml')
                require(type(item.get('lesson')) is int and item['lesson'] > 0, f'{source}: positive integer lesson required')
                lesson_key = (*series_key, item['lesson'])
                require(lesson_key not in used_lessons, f'{source}: duplicate lesson')
                used_lessons.add(lesson_key)
                item['series_slug'] = series[series_key]['slug']
            else:
                require('lesson' not in item, f'{source}: standalone article cannot have lesson')

            item['path'] = f"articles/{item['slug']}.html"
            articles.append(item)

        require(item['path'] not in used_paths, f'{source}: duplicate or reserved path')
        used_paths.add(item['path'])

    return articles, pages


def build_series_catalog(articles, categories, series, show_empty):
    """Group visible posts by series and assign previous and next links."""
    catalog = {}

    for category in categories:
        category_articles = [
            article for article in articles if article['category'] == category['name']
        ]
        for (category_name, series_name), settings in series.items():
            if category_name != category['name']:
                continue

            members = sorted(
                (article for article in category_articles if article['series'] == series_name),
                key=lambda article: article['lesson'],
            )
            if not members and not show_empty:
                continue

            for index, article in enumerate(members):
                article['prev'] = members[index - 1] if index else None
                article['next'] = members[index + 1] if index + 1 < len(members) else None
                article['planned'] = article['lesson'] < settings.get('total_lessons', article['lesson'])

            series_slug = settings['slug']
            catalog[series_slug] = dict(
                settings,
                entries=members,
                count=sum(article['published'] for article in members),
                category_slug=category['slug'],
                path=f'articles/series/{series_slug}.html',
            )

    return catalog


def build(preview=False, output=None, *, deploy=False):
    """Stage, validate, and install a production or preview build."""
    require(
        not deploy or (output is not None and not preview),
        'Root deployment needs a production output directory',
    )
    default = ROOT / ('preview' if preview else 'dist')
    target = Path(os.path.abspath(Path(output).expanduser())) if output is not None else default
    require(target.resolve() == target, f'Output directory cannot use a link or junction: {target}')
    require(not ROOT.is_relative_to(target), f'Output directory cannot contain the source project: {target}')
    inputs = ('assets', 'content', 'examples', 'templates', 'tests', '.git')
    require(
        not any(target.is_relative_to(ROOT / name) for name in inputs),
        f'Output directory cannot be inside project inputs: {target}',
    )
    require(
        not preview or not target.is_relative_to(ROOT / 'dist'),
        'Preview output cannot be inside the production dist directory',
    )

    manifest = None
    if target != default and not deploy:
        manifest = target.with_name(f'.{target.name}.build-output.json')

    config = yaml.safe_load((ROOT / 'site.yaml').read_text(encoding='utf-8'))
    mode = config['build']['preview' if preview else 'production']
    site = config['site']
    require(preview or not mode['include_drafts'], 'Production must exclude drafts')

    site_url = urlsplit(site['url'])
    require(site_url.scheme == 'https' and site_url.netloc, 'site.url must be HTTPS')
    if site['github_url']:
        profile = urlsplit(site['github_url'])
        require(
            profile.scheme == 'https' and profile.netloc == 'github.com' and profile.path.strip('/'),
            'Set a valid https://github.com/profile URL',
        )
    if site.get('linkedin_url'):
        profile = urlsplit(site['linkedin_url'])
        host = profile.hostname or ''
        require(
            profile.scheme == 'https'
            and (host == 'linkedin.com' or host.endswith('.linkedin.com'))
            and profile.path.strip('/')
            and profile.username is None,
            'Set a valid https://www.linkedin.com/in/profile URL',
        )

    categories = {}
    series = {}
    used_slugs = set()
    for category in config['categories']:
        category_slug = slug(category['slug'])
        require(
            category['name'] not in categories and category_slug not in used_slugs,
            'Duplicate category name or slug',
        )
        used_slugs.add(category_slug)
        categories[category['name']] = category

    for settings in config.get('series', []):
        series_slug = slug(settings['slug'])
        series_key = (settings['category'], settings['name'])
        require(
            settings['category'] in categories and series_key not in series and series_slug not in used_slugs,
            'Invalid or duplicate series',
        )
        used_slugs.add(series_slug)
        series[series_key] = settings

    ordered_categories = sorted(categories.values(), key=lambda category: category['order'])
    recent_settings = config.get('home', {}).get('recent_posts', {})
    recent_limit = recent_settings.get('limit', 10)
    recent_category = recent_settings.get('category') or ''
    require(
        type(recent_limit) is int and 1 <= recent_limit <= 10,
        'home.recent_posts.limit must be an integer from 1 to 10',
    )
    require(
        not recent_category or any(category['slug'] == recent_category for category in ordered_categories),
        f'home.recent_posts.category: unknown category slug {recent_category!r}',
    )

    articles, pages = load_content(categories, series)
    include_drafts = mode['include_drafts']
    visible_articles = [article for article in articles if article['published'] or include_drafts]
    visible_pages = [page for page in pages if page['published'] or include_drafts]

    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.build-', dir=target.parent) as temp:
        staging = Path(temp)
        out = staging / 'site'
        shutil.copytree(ROOT / 'assets', out)

        words_per_minute = config['articles']['words_per_minute']
        for item in visible_articles + visible_pages:
            html, headings, word_count = render_body(
                item['body'], item['source'], out, item['path'], about=item['path'] == 'about.html',
            )
            item['html'] = html
            item['headings'] = headings
            item['minutes'] = max(1, math.ceil(word_count / words_per_minute))

        show_empty_series = not config['articles']['hide_empty_series'] or mode['show_empty_series']
        active_series = build_series_catalog(visible_articles, ordered_categories, series, show_empty_series)
        standalone = sorted(
            (article for article in visible_articles if not article['series']),
            key=lambda article: article['date'],
            reverse=True,
        )
        available_pages = (
            {'index.html', 'articles/index.html'}
            | {page['path'] for page in visible_pages}
            | {settings['path'] for settings in active_series.values()}
        )
        config['navigation'] = [
            item for item in config['navigation'] if item['enabled'] and item['path'] in available_pages
        ]
        base_url = site['url'].rstrip('/')
        public_urls = []

        def write_page(template, path, title, description, active, not_found=False, **kwargs):
            """Render one page and record its canonical URL when it belongs in the sitemap."""
            def rel(destination):
                """Resolve a site path from this page, using root-relative URLs on the 404 page."""
                if not_found:
                    return '/' + destination
                return os.path.relpath(destination, Path(path).parent).replace(os.sep, '/')

            # Index pages use their directory URL and other pages omit the HTML extension.
            canonical_path = path[:-len('index.html')] if Path(path).name == 'index.html' else path[:-len('.html')]
            canonical = f'{base_url}/{canonical_path}'
            if not preview and not not_found:
                public_urls.append(canonical)

            context = dict(
                cfg=config,
                preview=preview,
                not_found=not_found,
                is_home=path == 'index.html',
                year=dt.date.today().year,
                rel=rel,
                canonical=canonical,
                title=title,
                description=description,
                active=active,
                article=None,
            )
            context.update(kwargs)

            destination = out / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(ENV.get_template(template).render(**context), encoding='utf-8')

        catalog_categories = {settings['category_slug'] for settings in active_series.values()} | {
            article['category_slug'] for article in standalone
        }
        published_articles = sorted(
            (article for article in visible_articles if article['published']),
            key=lambda article: article['date'],
            reverse=True,
        )
        recent_feeds = {'': published_articles[:recent_limit]}
        for category in ordered_categories:
            category_slug = category['slug']
            posts = [article for article in published_articles if article['category_slug'] == category_slug]
            if posts or category_slug == recent_category:
                recent_feeds[category_slug] = posts[:recent_limit]

        write_page(
            'home.html', 'index.html', 'Home', site['tagline'], 'Home',
            categories=ordered_categories,
            catalog_categories=catalog_categories,
            recent_feeds=recent_feeds,
            recent_category=recent_category,
        )
        write_page(
            'articles.html', 'articles/index.html', 'Articles', 'Learning series and standalone articles.', 'Articles',
            series_list=active_series.values(),
            standalone=standalone,
            filter_categories=[category for category in ordered_categories if category['slug'] in catalog_categories],
        )
        for settings in active_series.values():
            write_page(
                'series.html', settings['path'], settings['name'], settings['description'], 'Articles',
                series=settings,
            )
        for article in visible_articles:
            write_page(
                'article.html', article['path'], article['title'], article['description'], 'Articles',
                article=article,
                article_series=active_series.get(article['series_slug']),
            )
        for page in visible_pages:
            active_label = next(
                (item['label'] for item in config['navigation'] if item['path'] == page['path']),
                page['title'],
            )
            write_page('page.html', page['path'], page['title'], page['description'], active_label, page=page)
        write_page('404.html', '404.html', 'Page not found', 'This page could not be found.', None, not_found=True)

        if not preview:
            sitemap = ET.Element('urlset', xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
            for canonical in sorted(public_urls):
                url = ET.SubElement(sitemap, 'url')
                ET.SubElement(url, 'loc').text = canonical
            ET.indent(sitemap)
            ET.ElementTree(sitemap).write(out / 'sitemap.xml', encoding='utf-8', xml_declaration=True)
            (out / 'robots.txt').write_text(
                f'User-agent: *\nAllow: /\nSitemap: {base_url}/sitemap.xml\n',
                encoding='utf-8',
            )

        validate_links(out)
        if deploy:
            lock = target.with_name(f'.{target.name}.deploy.lock')
            with lock.open('x'):
                pass
            try:
                deploy_to_root(out, target, staging)
            finally:
                lock.unlink()
            print(f'Built {target}: {len(visible_articles)} articles, {len(visible_pages)} pages. Internal links validated.')
            return
        if manifest:
            require(not manifest.exists() or (manifest.is_file() and manifest.resolve() == manifest),
                    f'Invalid build manifest: {manifest}')
            if target.exists() and target.is_dir() and any(target.iterdir()):
                require(manifest.is_file(), f'Choose a new, empty, or previously built output directory: {target}')
                previous = json.loads(manifest.read_text(encoding='utf-8'))
                require(isinstance(previous, list) and all(isinstance(path, str) for path in previous),
                        f'Invalid build manifest: {manifest}')
                require(set(output_entries(target)).issubset(previous),
                        f'Output directory contains files or folders outside the previous build: {target}')
            staged_manifest = staging / 'manifest.json'
            staged_manifest.write_text(json.dumps(output_entries(out), indent=2) + '\n', encoding='utf-8')

        # Keep the previous build available until the validated replacement is ready.
        backup = staging / 'previous'
        if target.exists():
            require(target.is_dir(), f'Build output must be a directory: {target}')
            target.rename(backup)
        try:
            out.rename(target)
        except OSError:
            if backup.exists() and not target.exists():
                backup.rename(target)
            raise
        if manifest:
            try:
                staged_manifest.replace(manifest)
            except OSError:
                target.rename(out)
                if backup.exists():
                    backup.rename(target)
                raise
    print(f'Built {target}: {len(visible_articles)} articles, {len(visible_pages)} pages. Internal links validated.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview', action='store_true')
    destination = parser.add_mutually_exclusive_group()
    destination.add_argument(
        '--output', type=Path, metavar='DIRECTORY',
        help='Write to this directory instead of dist or preview',
    )
    destination.add_argument(
        '--deploy-dir', type=Path, metavar='DIRECTORY',
        help='Write production files directly into a Cloudflare deployment repository',
    )
    args = parser.parse_args()
    try:
        build(args.preview, args.deploy_dir or args.output, deploy=args.deploy_dir is not None)
    except (ValueError, KeyError, TypeError, OSError, yaml.YAMLError) as error:
        parser.exit(1, f'Build error: {error}\n')
