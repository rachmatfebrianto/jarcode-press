"""Build a static site from UTF-8 Markdown and YAML. No network required."""
import argparse, datetime as dt, json, math, os, re, shutil, tempfile
from pathlib import Path
from urllib.parse import urlsplit, unquote
from xml.etree import ElementTree as ET
import yaml
from bs4 import BeautifulSoup
from jinja2 import Environment, FileSystemLoader, select_autoescape, StrictUndefined
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parent
MD = MarkdownIt('commonmark', {'html': False}).enable('table').enable('strikethrough')
ENV = Environment(loader=FileSystemLoader(ROOT/'templates'), autoescape=select_autoescape(['html']), undefined=StrictUndefined)
SLUG = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*\Z')

def require(ok, msg):
    if not ok: raise ValueError(msg)

def slug(s):
    require(isinstance(s,str) and SLUG.fullmatch(s), f'Invalid slug: {s!r}')
    return s

def load_markdown(path):
    raw = path.read_text(encoding='utf-8-sig')
    m = re.match(r'^---\s*\n(.*?)\n---\s*\n(.*)$', raw, re.S)
    require(m, f'{path}: missing YAML front matter')
    data = yaml.safe_load(m[1]); require(isinstance(data,dict),f'{path}: metadata must be a mapping')
    for key in ('title','slug','description'):
        require(isinstance(data.get(key),str) and data[key].strip(),f'{path}: missing {key}')
    slug(data['slug']); require(type(data.get('published')) is bool,f'{path}: published must be true or false')
    require(m[2].strip(), f'{path}: empty body')
    return data,m[2]

def render_body(body, path, output, target, about=False):
    soup = BeautifulSoup(MD.render(body),'html.parser')
    headings=[]; used=set()
    section = None
    for h in soup.find_all(['h1','h2','h3','h4','h5','h6']):
        require(h.name!='h1',f'{path}: use H2 or lower in article body')
        if h.name not in ('h2','h3'): continue
        base=re.sub(r'[^a-z0-9]+','-',h.get_text().lower()).strip('-') or 'section'; ident=base; i=2
        while ident in used: ident=f'{base}-{i}'; i+=1
        used.add(ident)
        h['id'] = ident
        heading = dict(id=ident, text=h.get_text(), children=[])
        if h.name == 'h2':
            headings.append(heading)
            section = heading
        elif section is None:
            headings.append(heading)
        else:
            section['children'].append(heading)
    for table in soup.find_all('table'):
        table.wrap(soup.new_tag('div',attrs={'class':'tablewrap'}))
    for code in soup.select('pre code'):
        classes=code.get('class',[]); code['class']=[('language-plaintext' if c=='language-text' else c) for c in classes] or ['language-plaintext']
    # Local images are copied only when referenced by included content.
    for img in soup.find_all('img'):
        url=img.get('src',''); u=urlsplit(url)
        if u.scheme or u.netloc: continue
        source=(path.parent/unquote(u.path)).resolve()
        require(source.is_relative_to(ROOT/'content') and source.is_file(),f'{path}: invalid image {url}')
        require(source.suffix.lower() in {'.png','.jpg','.jpeg','.gif','.webp','.svg','.avif'},f'{path}: unsupported image {url}')
        dest=Path('media')/source.relative_to(ROOT/'content'); out=output/dest; out.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(source,out)
        img['src']=os.path.relpath(dest,Path(target).parent).replace(os.sep,'/')
        img['loading']='lazy'
    if about:
        first=soup.find('p');
        if first: first['class']='about-greeting'
        # Present the Markdown interest list using the approved outline icons.
        h=next((h for h in soup.find_all('h2') if h.get_text()=='My Interests'),None)
        if h:
            ul=h.find_next_sibling()
            if ul and ul.name=='ul':
                ul['class']='about-interests'; icon_macro=ENV.get_template('icons.html').module.icon
                for li in ul.find_all('li',recursive=False):
                    strong=li.find('strong');
                    if not strong: continue
                    name=strong.get_text(); description=li.get_text().split(name,1)[1].lstrip(' —:-\n'); li.clear()
                    li.append(BeautifulSoup(str(icon_macro(name)),'html.parser')); div=soup.new_tag('div'); title=soup.new_tag('h3');title.string=name;div.append(title);p=soup.new_tag('p');p.string=description;div.append(p);li.append(div)
        for h in list(soup.find_all('h2')):
            section=soup.new_tag('section'); h.insert_before(section); section.append(h.extract())
            while section.next_sibling:
                nxt=section.next_sibling
                if getattr(nxt,'name',None) in ('h2','section') or (getattr(nxt,'name',None)=='p' and nxt.find('em',recursive=False) and nxt.get_text().strip()=='Stay curious. Keep learning. Keep building.'): break
                section.append(nxt.extract())
        for p in soup.find_all('p'):
            if p.get_text().strip()=='Stay curious. Keep learning. Keep building.': p['class']='about-signature'
    words=len(re.findall(r'\S+',soup.get_text(' ',strip=True)))
    return str(soup),headings,words

def validate_links(output):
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
    entries = []
    for path in directory.rglob('*'):
        require(path.resolve() == path, f'Output contains a link or junction: {path}')
        entries.append(path.relative_to(directory).as_posix())
    return sorted(entries)


def read_wrangler_config(path):
    # Match strings first so URLs and comment-like text inside them are preserved.
    tokens = r'"(?:[^"\\]|\\.)*"|//[^\r\n]*|/\*[\s\S]*?\*/'
    text = re.sub(tokens, lambda match: match[0] if match[0].startswith('"') else ' ',
                  path.read_text(encoding='utf-8-sig'))
    text = re.sub(r'"(?:[^"\\]|\\.)*"|,(?=\s*[]}])',
                  lambda match: '' if match[0] == ',' else match[0], text)
    return json.loads(text)


def deploy_to_root(out, target, staging):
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


def build(preview=False, output=None, *, deploy=False):
    require(not deploy or (output is not None and not preview), 'Root deployment needs a production output directory')
    default = ROOT / ('preview' if preview else 'dist')
    target = Path(os.path.abspath(Path(output).expanduser())) if output is not None else default
    require(target.resolve() == target, f'Output directory cannot use a link or junction: {target}')
    require(not ROOT.is_relative_to(target), f'Output directory cannot contain the source project: {target}')
    inputs = ('assets', 'content', 'examples', 'templates', 'tests', '.git')
    require(not any(target.is_relative_to(ROOT / name) for name in inputs),
            f'Output directory cannot be inside project inputs: {target}')
    require(not preview or not target.is_relative_to(ROOT / 'dist'),
            'Preview output cannot be inside the production dist directory')
    manifest = target.with_name(f'.{target.name}.build-output.json') if target != default and not deploy else None
    cfg=yaml.safe_load((ROOT/'site.yaml').read_text(encoding='utf-8')); mode=cfg['build']['preview' if preview else 'production']; site=cfg['site']
    require(preview or not mode['include_drafts'],'Production must exclude drafts')
    require(urlsplit(site['url']).scheme=='https' and urlsplit(site['url']).netloc,'site.url must be HTTPS')
    if site['github_url']:
        u=urlsplit(site['github_url']);require(u.scheme=='https' and u.netloc=='github.com' and u.path.strip('/'),'Set a valid https://github.com/profile URL')
    if site.get('linkedin_url'):
        profile = urlsplit(site['linkedin_url'])
        host = profile.hostname or ''
        require(profile.scheme == 'https' and (host == 'linkedin.com' or host.endswith('.linkedin.com'))
                and profile.path.strip('/') and profile.username is None,
                'Set a valid https://www.linkedin.com/in/profile URL')
    categories={}; series={}; all_ids=set()
    for c in cfg['categories']:
        s=slug(c['slug']); require(c['name'] not in categories and s not in all_ids,'Duplicate category name or slug'); all_ids.add(s);categories[c['name']]=c
    for s in cfg.get('series',[]):
        ident=slug(s['slug']); key=(s['category'],s['name']);require(s['category'] in categories and key not in series and ident not in all_ids,'Invalid or duplicate series');all_ids.add(ident);series[key]=s
    ordered_categories = sorted(categories.values(), key=lambda c: c['order'])
    recent_cfg = cfg.get('home', {}).get('recent_posts', {})
    recent_limit = recent_cfg.get('limit', 10)
    recent_category = recent_cfg.get('category') or ''
    require(type(recent_limit) is int and 1 <= recent_limit <= 10,
            'home.recent_posts.limit must be an integer from 1 to 10')
    require(not recent_category or any(c['slug'] == recent_category for c in ordered_categories),
            f'home.recent_posts.category: unknown category slug {recent_category!r}')
    records=[]; paths=set(); lessons=set(); pages=[]
    for p in sorted((ROOT/'content').rglob('*.md')):
        a,body=load_markdown(p); a.update(source=p,body=body)
        if p.is_relative_to(ROOT/'content/pages'):
            require(a.get('type')=='page',f'{p}: type must be page');a['path']=a['slug']+'.html';a.setdefault('show_title',True);pages.append(a)
        else:
            require(p.is_relative_to(ROOT/'content/articles'),f'{p}: unexpected Markdown directory')
            require(a.get('category') in categories,f'{p}: unknown category');require(isinstance(a.get('author'),str) and a['author'].strip(),f'{p}: author required')
            a['date']=str(a.get('date','')); require(re.fullmatch(r'\d{4}-\d{2}-\d{2}',a['date']),f'{p}: invalid date'); date=dt.date.fromisoformat(a['date']);a['short_date']=f'{date:%b} {date.day}, {date.year}';a['long_date']=f'{date:%B} {date.day}, {date.year}'
            a['category_slug']=categories[a['category']]['slug'];a.setdefault('series',None);a['series_slug']=None
            if a['series']:
                key=(a['category'],a['series']);require(key in series,f'{p}: series not defined in site.yaml');require(type(a.get('lesson')) is int and a['lesson']>0,f'{p}: positive integer lesson required'); lk=(*key,a['lesson']);require(lk not in lessons,f'{p}: duplicate lesson');lessons.add(lk);a['series_slug']=series[key]['slug']
            else: require('lesson' not in a,f'{p}: standalone article cannot have lesson')
            a['path']='articles/'+a['slug']+'.html';records.append(a)
        require(a['path'] not in paths and a['path'] not in ('index.html','articles/index.html','404.html'),f'{p}: duplicate or reserved path');paths.add(a['path'])
    visible=[a for a in records if a['published'] or mode['include_drafts']]; visible_pages=[a for a in pages if a['published'] or mode['include_drafts']]
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.build-', dir=target.parent) as tmp:
        staging = Path(tmp)
        out = staging / 'site'
        shutil.copytree(ROOT / 'assets', out)
        for a in visible+visible_pages:
            a['html'],a['headings'],words=render_body(a['body'],a['source'],out,a['path'],a in visible_pages and a['slug']=='about');a['minutes']=max(1,math.ceil(words/cfg['articles']['words_per_minute']))
        active_series = {}
        for c in ordered_categories:
            entries=[a for a in visible if a['category']==c['name']]
            for key,s in series.items():
                if key[0]!=c['name']: continue
                members=sorted([a for a in entries if a['series']==s['name']],key=lambda a:a['lesson'])
                if not members and cfg['articles']['hide_empty_series'] and not mode['show_empty_series']: continue
                for i,a in enumerate(members):
                    a['prev']=members[i-1] if i else None;a['next']=members[i+1] if i+1<len(members) else None;a['planned']=a['lesson']<s.get('total_lessons',a['lesson'])
                active_series[s['slug']] = dict(
                    s, entries=members, count=sum(a['published'] for a in members),
                    category_slug=c['slug'], path=f"articles/series/{s['slug']}.html",
                )
        standalone = sorted((a for a in visible if not a['series']), key=lambda a: a['date'], reverse=True)
        available = {'index.html', 'articles/index.html'} | {a['path'] for a in visible_pages} | {
            s['path'] for s in active_series.values()
        }
        cfg['navigation']=[n for n in cfg['navigation'] if n['enabled'] and n['path'] in available]
        base_url = site['url'].rstrip('/')
        public_urls = []

        def write(template, path, title, description, active, not_found=False, **kwargs):
            def rel(p):
                if not_found:
                    return '/' + p
                return os.path.relpath(p, Path(path).parent).replace(os.sep, '/')

            canonical = base_url + '/' + (path[:-10] if Path(path).name == 'index.html' else path[:-5])
            if not preview and not not_found:
                public_urls.append(canonical)
            context = dict(cfg=cfg, preview=preview, not_found=not_found, is_home=path == 'index.html',
                           year=dt.date.today().year, rel=rel, canonical=canonical, title=title,
                           description=description, active=active, article=None)
            context.update(kwargs)
            file = out / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(ENV.get_template(template).render(**context), encoding='utf-8')
        catalog_categories = {s['category_slug'] for s in active_series.values()} | {
            a['category_slug'] for a in standalone
        }
        published = sorted((a for a in visible if a['published']), key=lambda a: a['date'], reverse=True)
        recent_feeds = {'': published[:recent_limit]}
        for category in ordered_categories:
            category_slug = category['slug']
            posts = [a for a in published if a['category_slug'] == category_slug]
            if posts or category_slug == recent_category:
                recent_feeds[category_slug] = posts[:recent_limit]
        write('home.html', 'index.html', 'Home', site['tagline'], 'Home', categories=ordered_categories,
              catalog_categories=catalog_categories, recent_feeds=recent_feeds, recent_category=recent_category)
        write('articles.html', 'articles/index.html', 'Articles', 'Learning series and standalone articles.',
              'Articles', series_list=active_series.values(), standalone=standalone,
              filter_categories=[c for c in ordered_categories if c['slug'] in catalog_categories])
        for s in active_series.values():
            write('series.html', s['path'], s['name'], s['description'], 'Articles', series=s)
        for a in visible:
            write('article.html', a['path'], a['title'], a['description'], 'Articles',
                  article=a, article_series=active_series.get(a['series_slug']))
        for a in visible_pages: write('page.html',a['path'],a['title'],a['description'],next((n['label'] for n in cfg['navigation'] if n['path']==a['path']),a['title']),page=a)
        write('404.html', '404.html', 'Page not found', 'This page could not be found.', None, not_found=True)
        if not preview:
            sitemap = ET.Element('urlset', xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
            for canonical in sorted(public_urls):
                ET.SubElement(ET.SubElement(sitemap, 'url'), 'loc').text = canonical
            ET.indent(sitemap)
            ET.ElementTree(sitemap).write(out / 'sitemap.xml', encoding='utf-8', xml_declaration=True)
            (out / 'robots.txt').write_text(f'User-agent: *\nAllow: /\nSitemap: {base_url}/sitemap.xml\n', encoding='utf-8')
        validate_links(out)
        if deploy:
            lock = target.with_name(f'.{target.name}.deploy.lock')
            with lock.open('x'):
                pass
            try:
                deploy_to_root(out, target, staging)
            finally:
                lock.unlink()
            print(f'Built {target}: {len(visible)} articles, {len(visible_pages)} pages. Internal links validated.')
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
    print(f'Built {target}: {len(visible)} articles, {len(visible_pages)} pages. Internal links validated.')

if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview', action='store_true')
    destination = parser.add_mutually_exclusive_group()
    destination.add_argument('--output', type=Path, metavar='DIRECTORY', help='Write to this directory instead of dist or preview')
    destination.add_argument('--deploy-dir', type=Path, metavar='DIRECTORY', help='Write production files directly into a Cloudflare deployment repository')
    args = parser.parse_args()
    try: build(args.preview, args.deploy_dir or args.output, deploy=args.deploy_dir is not None)
    except (ValueError, KeyError, TypeError, OSError, yaml.YAMLError) as e: parser.exit(1, f'Build error: {e}\n')
