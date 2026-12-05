import {useEffect,useId,useRef,useState} from 'react';
import type {components} from './api';
import type {SelectedPaper} from './reading';
type CitationPage=components['schemas']['CitationPage'];
type CitationEntry=components['schemas']['CitationEntry'];
const statusLabels={available:'已读取来源参考文献列表',missing_list:'来源未提供参考文献列表，不代表没有引用',not_collected:'尚未采集当前资料的引文列表',unavailable:'最新来源核验失败，未使用旧列表冒充当前结果',differences:'最新来源信息有差异，需复核后再使用引文',unsupported:'尚未接入这类来源的引文采集'};
function referenceLabel(entry:CitationEntry){
  for(const key of ['article-title','unstructured'])if(typeof entry.reference[key]==='string'&&entry.reference[key])return entry.reference[key] as string;
  return entry.target_doi||'来源参考条目（无可用 DOI）';
}
export function Citations({workId,canRead,onRead,onClose}:{workId:number;canRead:boolean;onRead:(p:SelectedPaper)=>void;onClose:()=>void}){
  const dialog=useRef<HTMLDialogElement>(null);
  const marker=useId();
  const [trail,setTrail]=useState([workId]);
  const [direction,setDirection]=useState<'outgoing'|'incoming'>('outgoing');
  const [offset,setOffset]=useState(0);
  const [page,setPage]=useState<CitationPage|null>(null);
  const [error,setError]=useState('');
  const [active,setActive]=useState<number|null>(null);
  const current=trail[trail.length-1];
  const plotted=(page?.items.map((entry,i)=>({entry,i}))??[]).filter(({entry})=>entry.identity_warning===null).slice(0,10);
  useEffect(()=>{dialog.current!.showModal();},[]);
  useEffect(()=>{
    const controller=new AbortController();setPage(null);setError('');setActive(null);
    fetch(`/api/papers/${current}/citations?direction=${direction}&offset=${offset}&limit=20`,{signal:controller.signal})
      .then(async response=>{if(!response.ok)throw new Error(`读取引文失败：HTTP ${response.status}`);return response.json() as Promise<CitationPage>;})
      .then(result=>{setPage(result);dialog.current?.scrollTo(0,0);})
      .catch((e:Error)=>{if(!controller.signal.aborted)setError(e.message);});
    return ()=>controller.abort();
  },[current,direction,offset]);
  function navigate(next:number[]){setTrail(next);setOffset(0);}
  function locate(i:number){setActive(i);document.getElementById(`citation-${i}`)!.scrollIntoView({block:'nearest'});}
  return <dialog ref={dialog} className="related-dialog" aria-labelledby="citations-title" onCancel={e=>{e.preventDefault();onClose();}}>
    <div className="identity-row"><h2 id="citations-title">来源引文关系</h2><button onClick={onClose}>关闭引文</button></div>
    <p>实线箭头：引用者 → 被引用条目。依据 Crossref 收到的参考文献记录，不代表全文人工核实，也不是语义相似、支持/反驳或重要性评价。</p>
    {trail.length>1&&<button className="secondary" onClick={()=>navigate(trail.slice(0,-1))}>返回上一篇引文</button>}
    <nav aria-label="引文方向"><button className={direction==='outgoing'?'':'secondary'} aria-pressed={direction==='outgoing'} onClick={()=>{setDirection('outgoing');setOffset(0);}}>它引用了什么</button>
      <button className={direction==='incoming'?'':'secondary'} aria-pressed={direction==='incoming'} onClick={()=>{setDirection('incoming');setOffset(0);}}>库内谁引用它</button></nav>
    {error&&<p role="alert" className="error">{error}</p>}{!page&&!error&&<p role="status">正在读取来源引文…</p>}
    {page&&<><section className="related-source"><h3>{page.source.title}</h3>
      <p>中心论文自身列表：{statusLabels[page.status]}</p>
      {page.latest_check.error&&<p className="error">{page.latest_check.error}</p>}
      {page.evidence&&<p>来源报告 {page.evidence.declared_count??'未知'} 条；快照实际提供 {page.evidence.entry_count} 条。
        {page.evidence.declared_count!==null&&page.evidence.declared_count!==page.evidence.entry_count?'两者不一致，不能据此认为列表完整。':''}</p>}
      <p className="muted">当前可用列表覆盖 {page.covered_sources} / {page.corpus_total} 篇本地论文；仅使用已采集的 Crossref 快照。库内引用数不是全球被引次数。未收录的 DOI 保留外部链接，无 DOI 条目不猜测匹配。来源列表顺序不是重要性排名。</p>
      <div className="actions"><a href={`/api/versions/${page.source.work_version_id}/citation-snapshots`} target="_blank" rel="noreferrer">引文历史快照（JSON）</a>
        <a href={`/api/versions/${page.source.work_version_id}/checks`} target="_blank" rel="noreferrer">来源核验历史</a>
        {canRead&&<button onClick={()=>onRead(page.source)}>收藏 / 阅读笔记</button>}</div>
    </section>
    <p>{direction==='outgoing'?'参考文献':'库内引用'}条目：{page.total} · 本页 {page.items.length} 条</p>
    {page.total===0&&<p>{direction==='incoming'?'当前采集范围内没有入向引用记录，不能据此断言无人引用。':page.status==='available'?'当前来源快照提供了空列表；不保证论文全文没有参考文献。':'当前没有可展示的来源引文列表。'}</p>}
    <div className="related-workspace"><section className="related-map citation-map" aria-label="有向引文图">
      <svg viewBox="0 0 400 400" role="group" aria-label="引用者指向被引条目">
        <defs><marker id={marker} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z"/></marker></defs>
        {plotted.map(({entry,i},plotIndex)=>{
          const angle=-Math.PI/2+plotIndex*2*Math.PI/plotted.length, dx=Math.cos(angle),dy=Math.sin(angle);
          const x=200+155*dx,y=200+155*dy;
          return <g key={i}><line x1={200+45*dx} y1={200+45*dy} x2={x-23*dx} y2={y-23*dy}
            markerEnd={direction==='outgoing'?`url(#${marker})`:undefined} markerStart={direction==='incoming'?`url(#${marker})`:undefined}/>
            <g role="button" tabIndex={0} aria-pressed={active===i} aria-label={`定位引文 ${offset+i+1}`} onClick={()=>locate(i)}
              onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();locate(i);}}}>
              <title>{direction==='outgoing'?referenceLabel(entry):entry.citing.title}</title><circle cx={x} cy={y} r="19"/><text x={x} y={y} dy=".35em">{offset+i+1}</text>
            </g></g>;
        })}<circle className="center" cx="200" cy="200" r="42"/><text x="200" y="200" dy=".35em">当前论文</text>
      </svg><p className="muted">图示本页 {plotted.length} 条；自指 DOI 条目保留待核对，不绘制跨论文连线。编号对应右侧条目。布局不表示距离或重要性，同一 DOI 的重复源条目保持原样。</p>
    </section><section aria-label="引文列表">
      {page.items.map((entry,i)=>{
        const other=direction==='outgoing'?entry.target_work_id:entry.citing.work_id;
        return <article className="related-paper" data-active={active===i} id={`citation-${i}`} key={`${entry.evidence.check_id}-${entry.ordinal}`}>
          <h3>{offset+i+1}. {direction==='outgoing'?referenceLabel(entry):entry.citing.title}</h3>
          <p>{entry.citing.title} → {entry.target_doi||'无可用 DOI 的参考条目'}</p>
          {entry.identity_warning==='self_reference'&&<p className="extraction-warning">来源 DOI 指向引用者自身，待核对。该匹配不能作为已确认的跨论文引用；请检查原始文字与 DOI 来源。</p>}
          {entry.target_doi&&<a href={`https://doi.org/${encodeURIComponent(entry.target_doi)}`} target="_blank" rel="noreferrer">被引论文 DOI</a>}
          <p>{entry.target_work_id===null?'被引条目尚未匹配本地 DOI 论文':'已按 DOI 精确关联本地论文'}</p>
          <details><summary>引文来源与原始字段</summary>
            <p>Crossref · {new Date(entry.evidence.check.checked_at!).toLocaleString('zh-CN')} · 来源条目 #{entry.ordinal} · 引用者元数据 #{entry.citing.work_version_id}</p>
            <p>标识、标题和作者匹配后解析来源列表；被引条目的 DOI 及其他字段未经逐条全文核对。</p>
            <p className="digest">响应 SHA256：{entry.evidence.check.response_sha256}</p>
            <a href={entry.evidence.check.request_url!} target="_blank" rel="noreferrer">Crossref 当前记录</a> · <a href={`/api/citation-snapshots/${entry.evidence.check_id}?offset=${entry.ordinal-1}&limit=1`} target="_blank" rel="noreferrer">本条历史快照（JSON）</a>
            <pre className="citation-fields">{JSON.stringify(entry.reference,null,2)}</pre>
          </details>
          {other!==null&&other!==current&&<button className="secondary" onClick={()=>navigate([...trail,other])}>从这篇查看引文</button>}
        </article>;
      })}
    </section></div>
    <nav aria-label="引文分页"><button disabled={offset===0} onClick={()=>setOffset(Math.max(0,offset-20))}>上一页引文</button><button disabled={offset+page.limit>=page.total} onClick={()=>setOffset(offset+20)}>下一页引文</button></nav>
    </>}
  </dialog>;
}
