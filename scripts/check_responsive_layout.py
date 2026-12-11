"""Browser regression for the shared canvas, including every generated report."""
import argparse
import asyncio
from collections import Counter
from pathlib import Path

from playwright.async_api import async_playwright

VIEW = """() => {
  const root=document.documentElement, layout=document.querySelector('.rwd-preview');
  if(!layout) return {page:root.clientWidth,scroll:root.scrollWidth,layout:null};
  const box=e=>{const r=e.getBoundingClientRect();return [r.left,r.width];};
  const title=layout.querySelector(':scope > h1');
  const panels=[...layout.querySelectorAll(':scope > :is(.data-scroll,.daily-table-desktop,.md-typeset__scrollwrap,.daily-cards,.thread-feed,.report-archive,.report-feature,.rwd-preview-outline)')]
    .filter(e=>e.clientWidth>0).map(e=>({
      cls:e.className, box:box(e), overflow:e.scrollWidth-e.clientWidth,
      table:e.matches('.data-scroll,.daily-table-desktop,.md-typeset__scrollwrap'),
      wide:e.hasAttribute('tabindex')||e.matches('.daily-table-desktop'),
    }));
  const header=document.querySelector('header');
  return {page:root.clientWidth,scroll:root.scrollWidth,layout:box(layout),title:title?box(title):null,
    panels, nav:header.querySelectorAll('.market-header-nav a').length,
    navDisplay:getComputedStyle(header.querySelector('.market-header-nav')).display,
    drawer:getComputedStyle(header.querySelector('[for=__drawer]')).display,
    heading: title?.textContent, links:[...layout.querySelectorAll('.rwd-preview-outline a')].length,
    cards: [...layout.querySelectorAll('.daily-cards')].map(n=>Boolean(n.offsetWidth))
  };
}"""

def same(a, b):
    return a is not None and b is not None and all(abs(x-y) <= 1 for x,y in zip(a,b))

async def main(args):
    paths = sorted('/'+p.relative_to(args.site_dir).as_posix().removesuffix('index.html')
                   for p in args.site_dir.rglob('index.html'))
    assert '/' in paths
    failures=[]
    coverage=Counter()
    def kind(path):
        if path=='/': return 'home'
        if path in ('/daily/','/weekly/'): return 'archive'
        if path.startswith('/daily/'): return 'daily'
        if path.startswith('/weekly/'): return 'weekly'
        if path.startswith('/market/'): return 'asset'
        return 'tool'
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path=args.chromium,args=['--no-sandbox','--no-proxy-server'])
        guard=asyncio.Semaphore(8)
        async def check(width,mode):
            async with guard:
                context=await b.new_context(viewport={'width':width,'height':820},color_scheme=mode)
                await context.route("https://**",lambda r:r.abort())
                page=await context.new_page()
                await page.goto(args.base_url + '/',wait_until='load')
                home=await page.evaluate(VIEW)
                assert home['layout'] is not None and home['title'] is not None
                for path in paths:
                    response=await page.goto(args.base_url+path,wait_until='load')
                    assert response and response.ok,(width,mode,path)
                    x=await page.evaluate(VIEW)
                    coverage[kind(path)]+=1
                    if x['scroll']!=x['page'] or not same(x['layout'],home['layout']) or not same(x['title'],home['title']):
                        failures.append((width,mode,path,'canvas',home['title'],x.get('title'),x.get('scroll')))
                    if x.get('nav')!=5 or (x['navDisplay']=='flex')!=(width>=1220) or (x['drawer']=='none')!=(width>=1220):
                        failures.append((width,mode,path,'navigation'))
                    if kind(path) in ('daily','weekly','archive','asset'):
                        for panel in x['panels']:
                            if not same(panel['box'],home['layout']):
                                failures.append((width,mode,path,'panel boundaries',panel))
                            if panel['table'] and panel['overflow']>1 and (width>=1024 or not panel['wide']):
                                failures.append((width,mode,path,'unnecessary table scroll',panel))
                        if x['cards'] and any(v!=(width<=768) for v in x['cards']):
                            failures.append((width,mode,path,'phone cards',x['cards']))
                if (args.site_dir/'404.html').is_file():
                    await page.goto(args.base_url+'/404.html',wait_until='load')
                    sizes=await page.evaluate('[document.documentElement.scrollWidth,document.documentElement.clientWidth]')
                    if sizes[0]!=sizes[1]: failures.append((width,mode,'/404.html','overflow'))
                print(f'{width}px {mode}: {len(paths)} content pages',flush=True)
                await context.close()
        await asyncio.gather(*(check(w,m) for w in args.widths for m in args.themes))
        await b.close()
    print('Page checks:',dict(coverage),flush=True)
    if failures:
        for issue in failures[:35]: print(issue)
        print(f'{len(failures)} failures')
        raise SystemExit(1)
    print('No width, alignment, navigation or table findings.')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site-dir',type=Path,default=Path('site'))
    parser.add_argument('--base-url',default='http://127.0.0.1:8250')
    parser.add_argument('--chromium')
    parser.add_argument('--widths',type=int,nargs='+',default=[320,390,768,1024,1280,1440,1920])
    parser.add_argument('--themes',choices=['light','dark'],nargs='+',default=['light','dark'])
    asyncio.run(main(parser.parse_args()))
