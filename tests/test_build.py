import json, shutil, tempfile, unittest, sys
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
import yaml
from bs4 import BeautifulSoup
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import build as builder

class BuildTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.root=Path(self.temp.name)
        for name in ['content','templates','assets']: shutil.copytree(builder.ROOT/name,self.root/name)
        shutil.copy2(builder.ROOT/'site.yaml',self.root/'site.yaml')
        self.ctx=patch.object(builder,'ROOT',self.root);self.ctx.start()
    def tearDown(self): self.ctx.stop();self.temp.cleanup()
    def html(self,path): return BeautifulSoup((self.root/path).read_text(encoding='utf-8'),'html.parser')
    def test_production_preview(self):
        folder = self.root / 'content/articles/applied-ai/local-ai-basics'
        first_post, _ = builder.load_markdown(next(folder.glob('*-model-inputs.md')))
        draft = next(folder.glob('*-reading-model-output.md'))
        second_post, _ = builder.load_markdown(draft)
        first = f"{first_post['slug']}.html"
        second = f"{second_post['slug']}.html"
        numbers = {first: first_post['lesson'], second: second_post['lesson']}
        config_path = self.root / 'site.yaml'
        config = yaml.safe_load(config_path.read_text(encoding='utf-8'))
        config['home']['recent_posts']['limit'] = 3
        config_path.write_text(yaml.safe_dump(config), encoding='utf-8')

        builder.build()
        builder.build(True)

        self.assertFalse((self.root / 'dist/articles' / second).exists())
        for mode, page, expected in (
            ('dist', first, [first]),
            ('preview', first, [first, second]),
            ('preview', second, [first, second]),
        ):
            with self.subTest(mode=mode, page=page):
                article = self.html(f'{mode}/articles/{page}')
                self.assertEqual(article.select_one('body > :first-child')['href'], '#main_content')
                self.assertEqual(article.select_one('article#main_content')['tabindex'], '-1')
                self.assertEqual(len(article.select('.article-sidebar > details')), 1)
                series_links = article.select('.series-lessons > li > a')
                self.assertEqual([a['href'] for a in series_links], expected)
                self.assertEqual([a['href'] for a in series_links if a.get('aria-current') == 'page'], [page])
                self.assertTrue(article.select_one('.series-lessons a[aria-current="page"] + .page-toc a[href^="#"]'))
                self.assertEqual(len(article.select('.page-toc')), 1)
                self.assertEqual(bool(article.select_one('.series-index')), page == second)
                self.assertEqual(article.select_one('.meta a')['href'], 'series/local-ai-basics.html')
                self.assertEqual(article.select_one('.meta a').get_text(strip=True), 'Local AI Basics')
                self.assertIn(f'Post {numbers[page]:02d}', article.select_one('.meta').get_text())
                index = self.html(f'{mode}/articles/index.html')
                row = index.select_one('#local-ai-basics')
                self.assertEqual(row.select_one('#applied-ai').get_text(strip=True), 'Applied AI')
                self.assertEqual(index.select_one('main h1').get_text(strip=True), 'Articles')
                self.assertEqual(index.select_one('.catalog-primary > h2').get_text(strip=True), 'Learning Series')
                self.assertEqual(row.select_one('.catalog-title a')['href'], 'series/local-ai-basics.html')
                catalog_actions = row.select('.catalog-actions a')
                self.assertEqual([(a.get_text(strip=True), a['href']) for a in catalog_actions],
                                 [('View all posts', 'series/local-ai-basics.html')])
                self.assertIsNone(index.select_one('.folder-index'))
                directory = self.html(f'{mode}/articles/series/local-ai-basics.html')
                self.assertEqual(directory.select_one('h1').get_text(strip=True), 'Local AI Basics')
                self.assertEqual(directory.select_one('.catalog-section > h2').get_text(strip=True), 'Posts')
                self.assertIn('1 published post', directory.select_one('main > .catalog-meta').get_text())
                self.assertEqual([a['href'] for a in directory.select('.lesson-directory-link')],
                                 [f'../{name}' for name in expected])
        python_series = 'articles/series/python-essentials.html'
        python_directory = self.html(f'dist/{python_series}')
        preview_index = self.html('preview/articles/index.html')
        self.assertEqual([option['value'] for option in preview_index.select('select[name="type"] option')],
                         ['', 'series', 'blog'])
        self.assertEqual([option['value'] for option in preview_index.select('select[name="category"] option')],
                         ['', 'systems-infrastructure', 'applied-ai', 'python'])
        self.assertIsNone(preview_index.select_one('[data-catalog-type="blog"] time'))
        self.assertNotIn('min read', preview_index.select_one('[data-catalog-type="blog"]').get_text())
        python_row = preview_index.select_one('#python-essentials')
        self.assertEqual(python_row.select_one('#python').get_text(strip=True), 'Python')
        self.assertEqual(python_row.select_one('.catalog-title a')['href'], 'series/python-essentials.html')
        self.assertEqual(python_directory.select_one('h1').get_text(strip=True), 'Python Essentials')
        python_links = [a['href'] for a in python_directory.select('.lesson-directory-link')]
        self.assertEqual(len(python_links), 2)
        self.assertEqual(python_links[0], '../values-and-names.html')
        self.assertEqual([h.get_text(strip=True) for h in python_directory.select('h2')], ['Posts'])
        self.assertEqual([int(row['value']) for row in python_directory.select('.catalog-list > li')],
                         [1, 2])
        self.assertEqual(python_directory.select_one('main > .catalog-meta').get_text(strip=True),
                         'Python · 2 published posts')
        home = self.html('dist/index.html')
        self.assertEqual(home.select_one('main h1.sr-only').get_text(strip=True), 'Home')
        self.assertEqual([h.get_text(strip=True) for h in home.select('main h2')],
                         ['What You’ll Find Here', 'Recent Posts'])
        topics = {item.h3.get_text(strip=True): item for item in home.select('.home-topic')}
        self.assertEqual(set(topics), {'Systems Infrastructure', 'Applied AI', 'Python'})
        self.assertTrue(all(item.select_one('svg[aria-hidden="true"]') for item in topics.values()))
        self.assertEqual(topics['Applied AI'].a['href'], 'articles/index.html#applied-ai')
        self.assertEqual(topics['Python'].a['href'], 'articles/index.html#python')
        recent = home.select('.recent-post-list > .recent-entry')
        self.assertEqual(len(recent), 3)
        dates = [row.time['datetime'] for row in recent]
        self.assertEqual(dates, sorted(dates, reverse=True))
        self.assertEqual(home.select_one('.recent-filter option[selected]')['value'], '')
        python_feed = home.select_one('template[data-recent-category="python"]')
        self.assertEqual(len(python_feed.select('.recent-entry')), 2)
        self.assertTrue(all(a.select_one('.sr-only').string.strip() == '(Series post)'
                            for a in python_feed.select('.recent-post-link')))
        infrastructure_feed = home.select_one('template[data-recent-category="systems-infrastructure"]')
        self.assertEqual(infrastructure_feed.select_one('.recent-post-link .sr-only').string.strip(),
                         '(Blog post)')

        home_url = home.select_one('link[rel="canonical"]')['href']
        self.assertEqual(home.select_one('link[rel="icon"]')['href'], 'favicon.ico')
        self.assertEqual(home.select_one('meta[property="og:image"]')['content'],
                         home_url + 'social-preview.png')
        for page in ('index.html', 'about.html', 'articles/index.html',
                     'articles/series/local-ai-basics.html', f'articles/{first}', '404.html'):
            with self.subTest(brand_page=page):
                icons = self.html(f'dist/{page}').select('a.brand > .brand-name > svg.brand-icon[aria-hidden="true"]')
                self.assertEqual(len(icons), 1)
        self.assertTrue(preview_index.select_one('#python-essentials .catalog-title svg'))
        self.assertTrue(preview_index.select_one('#local-ai-basics .catalog-title svg'))

        sitemap = ET.parse(self.root / 'dist/sitemap.xml')
        urls = {entry.text for entry in sitemap.findall('.//{http://www.sitemaps.org/schemas/sitemap/0.9}loc')}
        self.assertIn(home_url, urls)
        self.assertIn(home_url + 'articles/' + first[:-5], urls)
        self.assertNotIn(home_url + 'articles/' + second[:-5], urls)
        self.assertNotIn(home_url + '404', urls)
        self.assertFalse((self.root / 'preview/sitemap.xml').exists())
        self.assertIn('Sitemap: ' + home_url + 'sitemap.xml',
                      (self.root / 'dist/robots.txt').read_text(encoding='utf-8'))
        missing = self.html('dist/404.html')
        self.assertEqual(missing.select_one('meta[name="robots"]')['content'], 'noindex')
        self.assertIsNone(missing.select_one('link[rel="canonical"]'))
        self.assertEqual(missing.select_one('link[rel="stylesheet"]')['href'], '/style.css')
        self.assertEqual([link['href'] for link in missing.select('main a')], ['/index.html', '/articles/index.html'])

    def test_new_category_and_standalone(self):
        config = yaml.safe_load((self.root / 'site.yaml').read_text(encoding='utf-8'))
        config['categories'].append(dict(name='Cybersecurity', slug='cybersecurity', order=4))
        config['site']['github_url'] = 'https://github.com/example'
        config['site']['linkedin_url'] = 'https://www.linkedin.com/in/example'
        config['home']['recent_posts']['category'] = 'cybersecurity'
        (self.root / 'site.yaml').write_text(yaml.safe_dump(config), encoding='utf-8')
        p=self.root/'content/articles/new.md';p.write_text('---\ntitle: Test post\nslug: test-post\nauthor: Example Author\ndate: "2026-12-17"\npublished: true\ncategory: Cybersecurity\ndescription: Test description\n---\n\n### Intro\nTest.\n\n## Hello\n\n### Details\n\n## Next\n')
        builder.build();index=self.html('dist/articles/index.html');self.assertEqual(index.select_one('.catalog-entry #cybersecurity').get_text(strip=True),'Cybersecurity');self.assertTrue(index.select_one('.github-link'));self.assertTrue(self.html('dist/articles/test-post.html').select_one('.pager'))
        article = self.html('dist/articles/test-post.html')
        profiles = index.select('.social-links a')
        self.assertEqual([a['href'] for a in profiles],
                         ['https://github.com/example', 'https://www.linkedin.com/in/example'])
        home = self.html('dist/index.html')
        self.assertIn('articles/index.html#cybersecurity', [link['href'] for link in home.select('.home-topic h3 a')])
        self.assertEqual(home.select_one('.recent-filter option[selected]')['value'], 'cybersecurity')
        self.assertEqual([link['href'] for link in home.select('.recent-post-list .recent-post-link')],
                         ['articles/test-post.html'])
        self.assertIn('Blog Posts', [h.get_text(strip=True) for h in index.select('.catalog-section > h2')])
        row = index.select_one('#cybersecurity').find_parent('li')
        self.assertEqual(row.select_one('.catalog-title a')['href'], 'test-post.html')
        self.assertIsNone(article.select_one('.series-toc'))
        self.assertEqual([a['href'] for a in article.select('.page-toc > li > a')], ['#intro', '#hello', '#next'])
        self.assertEqual(article.select_one('a[href="#hello"] + ul a')['href'], '#details')
        p.write_text(p.read_text().replace('published: true','published: false'));builder.build();self.assertFalse((self.root/'dist/articles/test-post.html').exists());self.assertFalse(self.html('dist/articles/index.html').select_one('#cybersecurity'))
    def test_invalid_category(self):
        p=self.root/'content/articles/new.md';p.write_text('---\ntitle: Test\nslug: test\nauthor: Example Author\ndate: "2026-12-17"\npublished: true\ncategory: Unknown\ndescription: Test\n---\nText\n');
        with self.assertRaisesRegex(ValueError,'unknown category'): builder.build()

    def test_link_validation_checks_each_fragment_on_a_shared_target(self):
        output = self.root / 'output'
        guide = output / 'guide'
        guide.mkdir(parents=True)
        (output / 'index.html').write_text('<a href="/guide/#first">First</a><a href="guide/#second">Second</a>')
        target = guide / 'index.html'
        target.write_text('<h2 id="first">First</h2><h2 id="second">Second</h2>')
        builder.validate_links(output)

        target.write_text('<h2 id="first">First</h2>')
        with self.assertRaisesRegex(ValueError, 'broken anchor guide/#second'):
            builder.validate_links(output)

    def test_custom_output_replaces_generated_files_and_protects_other_files(self):
        output = self.root / 'custom output'
        source = self.root / 'content/articles/applied-ai/choosing-an-ai-model.md'
        builder.build(output=output)
        self.assertTrue((output / 'index.html').is_file())
        post = output / 'articles/choosing-an-ai-model.html'
        self.assertTrue(post.is_file())
        self.assertFalse((self.root / 'dist').exists())

        text = source.read_text(encoding='utf-8')
        source.write_text(text.replace('published: true', 'published: false', 1), encoding='utf-8')
        builder.build(output=output)
        self.assertFalse(post.exists())

        notes = output / 'notes.txt'
        notes.write_text('Keep this file.', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'outside the previous build'):
            builder.build(output=output)
        self.assertEqual(notes.read_text(encoding='utf-8'), 'Keep this file.')
        self.assertTrue((output / 'index.html').is_file())

    def test_deploy_updates_flat_site_and_preserves_repository_files(self):
        target = self.root / 'deployment'
        target.mkdir()
        (target / '.git').mkdir()
        (target / 'notes.txt').write_text('Keep this file.')
        (target / 'index.html').write_text('<h1>Home</h1>')
        (target / 'wrangler.jsonc').write_text(
            '{ // existing worker settings\n "name": "example", "assets": {"directory": "./dist",}, }'
        )
        (target / 'package.json').write_text('{"private":true}')

        for generation in (1, 2):
            staging = self.root / str(generation)
            site = staging / 'site'
            site.mkdir(parents=True)
            (site / 'index.html').write_text('<h1>Home</h1>')
            (site / ('old.html' if generation == 1 else 'new.html')).write_text('<p>Post</p>')
            builder.deploy_to_root(site, target, staging)

        self.assertFalse((target / 'old.html').exists())
        self.assertTrue((target / 'new.html').is_file())
        self.assertTrue((target / '.git').is_dir())
        self.assertEqual((target / 'notes.txt').read_text(), 'Keep this file.')
        self.assertEqual((target / 'package.json').read_text(), '{"private":true}')
        config = json.loads((target / 'wrangler.jsonc').read_text())
        self.assertEqual(config['name'], 'example')
        self.assertEqual(config['assets'], {'directory': '.', 'not_found_handling': '404-page'})
        self.assertIn('/wrangler.jsonc', (target / '.assetsignore').read_text().splitlines())
        self.assertIn('/.site-build-output.json', (target / '.gitignore').read_text().splitlines())


if __name__=='__main__': unittest.main()
