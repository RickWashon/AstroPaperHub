import { useEffect, useState, type FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import type { components } from './api';
import './style.css';
import { Claims } from './claims';
import { Identity, PersonalLibrary, ReadingEditor, type SelectedPaper } from './reading';
type PaperPage = components['schemas']['PaperPage'];

const checkLabels = {pending:'待核验', matched:'三项书目字段匹配', differences:'存在差异 · 待人工复核', unavailable:'核验受阻'};
const fieldLabels: Record<string, string> = {identity:'标识', title:'标题', authors:'作者（按顺序）'};
function App() {
  const [user, setUser] = useState<components['schemas']['UserView'] | null>();
  const [tab,setTab] = useState<'discovery'|'library'|'claims'>('discovery');
  const [selected,setSelected] = useState<SelectedPaper|null>(null);
  const [libraryRevision,setLibraryRevision] = useState(0);
  useEffect(()=>{setSelected(null);setTab('discovery');}, [user]);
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
    <section className="intro"><p className="eyebrow">ASTRONOMY · ASTROPHYSICS</p><h1>从一篇论文，开始探索。</h1><p>发现论文、核对来源，积累自己的阅读记录与研究问题。</p></section>
    <Identity user={user} onChange={setUser}/>
    <nav className="tabs" aria-label="工作区"><button aria-pressed={tab==='discovery'} onClick={()=>setTab('discovery')}>发现论文</button><button aria-pressed={tab==='library'} disabled={!user} onClick={()=>setTab('library')}>我的文献</button><button aria-pressed={tab==='claims'} disabled={!user} onClick={()=>setTab('claims')}>我的主张</button></nav>
    {tab==='claims' && user ? <Claims key={user.handle} onSource={setSelected}/> : tab==='library' && user ? <PersonalLibrary key={user.handle} revision={libraryRevision} onSelect={setSelected}/> : <>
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
        <details className="verification">
          <summary>来源核验：{checkLabels[paper.verification.status]}</summary>
          <p>核验范围仅为标识、标题与作者，不代表论文结论通过审核。摘要、日期、分类与文档版本尚未核验。</p>
          {paper.verification.checked_at && <p>{paper.verification.authority} · {new Date(paper.verification.checked_at).toLocaleString('zh-CN')}</p>}
          {paper.verification.error && <p className="error">{paper.verification.error}</p>}
          {Object.entries(paper.verification.fields).map(([name, field])=><div key={name}>
            <strong>{fieldLabels[name] || name}：{field.status === 'matched' ? '匹配' : field.status === 'missing' ? '权威记录缺失' : '不同'}</strong>
            {field.status !== 'matched' && <><p>导入值：{Array.isArray(field.imported) ? field.imported.join(', ') : field.imported}</p><p>权威记录：{Array.isArray(field.authority) ? field.authority.join(', ') : field.authority}</p></>}
          </div>)}
          {paper.verification.request_url && <p><a href={paper.verification.request_url} target="_blank" rel="noreferrer">查看核验来源</a> · <a href={`/api/versions/${paper.work_version_id}/checks`} target="_blank" rel="noreferrer">完整核验记录（JSON）</a></p>}
          {paper.verification.response_sha256 && <p className="digest">响应 SHA256：{paper.verification.response_sha256}</p>}
        </details>
        <a className="source" href={paper.source_url} target="_blank" rel="noreferrer">查看原文</a>{paper.metadata_source_url && <> · <a className="source" href={paper.metadata_source_url} target="_blank" rel="noreferrer">元数据来源</a></>}
        {user && <div className="actions"><button onClick={()=>setSelected(paper)}>收藏 / 阅读笔记</button></div>}
      </article>)}
      <nav aria-label="分页"><button disabled={page.offset===0} onClick={()=>setFilter({...filter, offset:Math.max(0, page.offset-20)})}>上一页</button><button disabled={page.offset+page.limit>=page.total} onClick={()=>setFilter({...filter, offset:page.offset+20})}>下一页</button></nav>
    </>}</div></>}
    {selected && user && <ReadingEditor key={`${user.handle}-${selected.work_id}`} paper={selected} onClose={()=>setSelected(null)} onSaved={()=>setLibraryRevision(v=>v+1)}/>}
    <footer>Astro Radar 是本批次发现入口；来源核验状态独立记录 · 本地开发原型</footer>
  </main>;
}
createRoot(document.getElementById('root')!).render(<App />);
