import { useEffect, useState, type FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import type { components } from './api';
import './style.css';
type PaperPage = components['schemas']['PaperPage'];

function App() {
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const [filter, setFilter] = useState({q:'', category:'', offset:0});
  const [page, setPage] = useState<PaperPage | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError(''); setPage(null);
    const params = new URLSearchParams({q:filter.q, offset:String(filter.offset), limit:'20'});
    if (filter.category) params.set('category', filter.category);
    fetch(`/api/papers?${params}`, {signal:controller.signal})
      .then(async response => {
        if (!response.ok) throw new Error(`查询失败：HTTP ${response.status}`);
        return response.json() as Promise<PaperPage>;
      })
      .then(setPage)
      .catch((e: Error) => { if (!controller.signal.aborted) setError(e.message); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [filter]);
  function search(event: FormEvent) {event.preventDefault(); setFilter({q:query, category, offset:0});}
  return <main>
    <header><a className="brand" href="/">AstroPaperHub <span>α</span></a><span>Paper Loop / 文献发现</span></header>
    <section className="intro"><p className="eyebrow">ASTRONOMY · ASTROPHYSICS</p><h1>从一篇论文，开始探索。</h1><p>浏览天文预印本与期刊论文，找到下一条研究线索。</p></section>
    <form onSubmit={search}>
      <label>标题与摘要<input value={query} onChange={e=>setQuery(e.target.value)} maxLength={200} placeholder="搜索星系、宇宙学或关键词" /></label>
      <label>研究领域<select value={category} onChange={e=>setCategory(e.target.value)}><option value="">全部领域</option><option value="astro-ph.GA">星系天体物理 · GA</option><option value="astro-ph.CO">宇宙学 · CO</option><option value="journal">期刊论文</option></select></label>
      <button type="submit">搜索文献</button>
    </form>
    <div aria-live="polite">{loading && <p>正在加载文献…</p>}{error && <p role="alert" className="error">{error}。请检查后端服务后重新搜索。</p>}
    {page && <><div className="results"><h2>文献列表</h2><span>{page.total} 篇 · 每篇展示已收录的最新资料</span></div>
      {page.total === 0 && <p className="empty">没有匹配的文献。可调整搜索条件；首次使用请先运行 arXiv 导入命令。</p>}
      {page.items.map(paper=><article key={paper.work_id}>
        <div className="meta"><span>{paper.primary_category}</span><span>{paper.source_name === 'arxiv' ? 'arXiv' : 'DOI'}:{paper.external_id} · {paper.version === null ? '版本未标注' : `v${paper.version}`}</span><time>{new Date(paper.updated_at).toLocaleDateString('zh-CN')}</time></div>
        <h2><a href={paper.source_url} target="_blank" rel="noreferrer">{paper.title}</a></h2>
        <p className="authors">{paper.authors.join(', ')}</p>
        {paper.abstract ? <details><summary>阅读摘要</summary><p className="abstract">{paper.abstract}</p></details> : <p className="authors">来源未提供摘要</p>}
        <a className="source" href={paper.source_url} target="_blank" rel="noreferrer">查看原文</a>{paper.metadata_source_url && <> · <a className="source" href={paper.metadata_source_url} target="_blank" rel="noreferrer">元数据来源</a></>}
      </article>)}
      <nav aria-label="分页"><button disabled={page.offset===0} onClick={()=>setFilter({...filter, offset:Math.max(0, page.offset-20)})}>上一页</button><button disabled={page.offset+page.limit>=page.total} onClick={()=>setFilter({...filter, offset:page.offset+20})}>下一页</button></nav>
    </>}</div><footer>公开元数据来自 arXiv 与期刊，由 Astro Radar 汇集 · 当前为本地开发版本</footer>
  </main>;
}
createRoot(document.getElementById('root')!).render(<App />);
