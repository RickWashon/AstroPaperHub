import {useEffect,useRef,useState} from 'react';
import type {components} from './api';
import type {SelectedPaper} from './reading';
import {PersonalGraphControls,usePersonalGraph} from './personalGraph';

type RelatedPage=components['schemas']['RelatedPage'];
type IndexedPaper=components['schemas']['IndexedPaper'];
const checkLabels={pending:'待核验',matched:'三项书目字段匹配',differences:'存在差异 · 待人工复核',unavailable:'核验受阻'};

function Basis({paper}:{paper:IndexedPaper}) {
  return <details className="related-basis"><summary>输入版本与来源核验：{checkLabels[paper.verification.status]}</summary>
    <p>{paper.source_name}:{paper.external_id} · {paper.version===null?'来源版本未标注':`来源 v${paper.version}`} · 元数据记录 #{paper.work_version_id}</p>
    <p>{paper.embedding.input_scope==='title_only'?'仅有标题':'完整标题与摘要'} · {paper.embedding.window_count} 个窗口 · {paper.embedding.token_count} tokens</p>
    <p className="digest">输入 SHA256：{paper.embedding.input_sha256}</p>
    <p>索引时间：{new Date(paper.embedding.indexed_at).toLocaleString('zh-CN')}</p>
    <p>核验范围为标识、标题与作者，不代表摘要、来源版本或科研结论已核实。</p>
    {paper.verification.error&&<p className="error">{paper.verification.error}</p>}
    <a href={`/api/versions/${paper.work_version_id}/checks`} target="_blank" rel="noreferrer">来源核验记录</a>
  </details>;
}

export function Related({workId,canRead,onRead,onClose}:{workId:number;canRead:boolean;onRead:(paper:SelectedPaper)=>void;onClose:()=>void}) {
  const dialog=useRef<HTMLDialogElement>(null);
  const [trail,setTrail]=useState([workId]);
  const [page,setPage]=useState<RelatedPage|null>(null);
  const [error,setError]=useState('');
  const [active,setActive]=useState<number|null>(null);
  const current=trail[trail.length-1];
  const personal=usePersonalGraph(current,canRead);
  const drag=useRef<{id:number;x:number;y:number;moved:boolean}|null>(null);
  const suppressClick=useRef(false);
  useEffect(()=>{dialog.current!.showModal();},[]);
  useEffect(()=>{
    const controller=new AbortController();setPage(null);setError('');setActive(null);
    fetch(`/api/papers/${current}/related?limit=10`,{signal:controller.signal}).then(async response=>{
      if(response.status===503)throw new Error('这篇论文的当前资料尚无可用索引，请联系维护者更新公开索引。');
      if(!response.ok)throw new Error(`读取关联失败：HTTP ${response.status}`);
      return response.json() as Promise<RelatedPage>;
    }).then(result=>{setPage(result);dialog.current?.scrollTo(0,0);})
      .catch((e:Error)=>{if(!controller.signal.aborted)setError(e.message);});
    return ()=>controller.abort();
  },[current]);
  function locate(id:number){if(canRead&&!personal.select(id))return;setActive(id);document.getElementById(`related-${id}`)!.scrollIntoView({block:'nearest'});}
  function close(){if(personal.canLeave())onClose();}
  function navigate(next:number[]){if(personal.canLeave())setTrail(next);}
  function position(id:number,i:number){
    const saved=personal.draft?.work_id===id?personal.draft.input.position:personal.nodes[id]?.position;
    const angle=-Math.PI/2+i*2*Math.PI/page!.items.length;
    return saved?{x:saved.x*400,y:saved.y*400}:{x:200+155*Math.cos(angle),y:200+155*Math.sin(angle)};
  }
  function move(id:number,x:number,y:number){personal.change(id,{position:{x:Math.min(.95,Math.max(.05,x/400)),y:Math.min(.95,Math.max(.05,y/400))}});}
  return <dialog ref={dialog} className="related-dialog" aria-labelledby="related-title" onCancel={e=>{e.preventDefault();close();}}>
    <div className="identity-row"><h2 id="related-title">论文语义关联 · 实验</h2><button onClick={close} disabled={personal.busy}>关闭关联</button></div>
    <p>连线表示公开标题摘要的算法语义相似，不是引文、支持或反驳关系，也不是论文重要性评价。</p>
    {trail.length>1&&<button className="secondary" disabled={personal.busy} onClick={()=>navigate(trail.slice(0,-1))}>返回上一篇</button>}
    {error&&<p role="alert" className="error">{error}</p>}
    {!page&&!error&&<p role="status">正在查找当前版本的语义近邻…</p>}
    {page&&<>
      <section className="related-source" aria-label="中心论文">
        <h3>{page.source.title}</h3>
        <Basis paper={page.source}/>
        <details><summary>中心论文摘要</summary><p className="abstract">{page.source.abstract||'来源未提供摘要'}</p></details>
        <a href={page.source.source_url} target="_blank" rel="noreferrer">阅读中心论文原文</a>
      </section>
      <p>索引覆盖 {page.indexed_total} / {page.corpus_total} 篇 · 本次显示 {page.items.length} 篇近邻</p>
      <div className="related-workspace">
        <section className="related-map" aria-label="局部关联图">
          <svg viewBox="0 0 400 400" role="group" aria-label="语义相似连线与论文节点">
            {page.items.map((paper,i)=>{
              const {x,y}=position(paper.work_id,i);
              return <g key={paper.work_id}>
                <line x1="200" y1="200" x2={x} y2={y}/>
                <g role="button" tabIndex={0} aria-label={`定位关联论文 ${i+1}：${paper.title}`} aria-pressed={active===paper.work_id}
                  onClick={()=>{if(suppressClick.current){suppressClick.current=false;return;}locate(paper.work_id);}}
                  onPointerDown={e=>{if(e.button!==0||!canRead||!personal.ready||personal.busy||active!==paper.work_id)return;
                    drag.current={id:paper.work_id,x:e.clientX,y:e.clientY,moved:false};e.currentTarget.setPointerCapture(e.pointerId);}}
                  onPointerMove={e=>{const d=drag.current;if(!d||d.id!==paper.work_id)return;
                    if(Math.hypot(e.clientX-d.x,e.clientY-d.y)>3)d.moved=true;
                    if(d.moved){const pt=new DOMPoint(e.clientX,e.clientY).matrixTransform(e.currentTarget.ownerSVGElement!.getScreenCTM()!.inverse());move(d.id,pt.x,pt.y);}}}
                  onPointerUp={e=>{if(drag.current){suppressClick.current=drag.current.moved;drag.current=null;e.currentTarget.releasePointerCapture(e.pointerId);}}}
                  onPointerCancel={()=>{drag.current=null;suppressClick.current=false;}}
                  onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();locate(paper.work_id);}
                    else if(canRead&&['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)){
                      e.preventDefault();if(personal.select(paper.work_id)){setActive(paper.work_id);move(paper.work_id,x+(e.key==='ArrowRight'?10:e.key==='ArrowLeft'?-10:0),y+(e.key==='ArrowDown'?10:e.key==='ArrowUp'?-10:0));}}}}>
                  <title>{paper.title}</title><circle cx={x} cy={y} r="19"/><text x={x} y={y} dy=".35em">{i+1}</text>
                </g>
              </g>;
            })}
            <circle className="center" cx="200" cy="200" r="42"/><text x="200" y="200" dy=".35em">当前论文</text>
          </svg>
          <p className="muted">虚线：算法语义相似。编号对应公共近邻排序；默认圆形或私人位置都不代表相似度或重要性。</p>
          {canRead&&<PersonalGraphControls graph={personal} page={page}/>}
          <details><summary>模型与关联依据</summary><p>{page.model_name} · {page.input_policy} · {page.method}</p>
            <p className="digest">模型签名：{page.model_signature}</p>
            <p>两端均使用所列元数据记录的已存向量。共同英文词干可帮助核对内容，但不是模型因果解释。缺摘要只用标题；未校准相关阈值，近邻也可能不相关。</p>
            <p>仅查询当前论文邻域，没有计算所有论文两两关系；公共关联不读取私人PDF、笔记或主张。</p>
          </details>
          {!canRead&&<p>关闭面板并登录后，可将关联论文保存到私人阅读记录。</p>}
        </section>
        <section className="related-list" aria-label="关联论文列表">
          {page.items.length===0&&<p>当前索引中没有其他可用论文，未生成关联连线。</p>}
          {page.items.map((paper,i)=><article key={paper.work_id} id={`related-${paper.work_id}`} className="related-paper" data-active={active===paper.work_id}>
            <h3>{i+1}. <a href={paper.source_url} target="_blank" rel="noreferrer">{paper.title}</a></h3>
            <p>算法语义相似 · 余弦值 {paper.cosine_similarity.toFixed(3)}</p>
            <p className="muted">共同英文词干：{paper.shared_terms.join(', ')||'无'} · {paper.embedding.input_scope==='title_only'?'仅有标题':'完整标题与摘要'}</p>
            <Basis paper={paper}/>
            <details><summary>关联论文摘要</summary><p className="abstract">{paper.abstract||'来源未提供摘要'}</p></details>
            {personal.nodes[paper.work_id]?.judgment&&<p className="personal-relevance">我的判断：{{relevant:'相关',uncertain:'待核对',not_relevant:'对我的研究不相关'}[personal.nodes[paper.work_id].judgment!.relevance]}{personal.nodes[paper.work_id].judgment_current===false?'（依据已变化）':''}</p>}
            <div className="actions"><button className="secondary" disabled={personal.busy} onClick={()=>navigate([...trail,paper.work_id])}>从这篇继续探索</button>
              {canRead&&<><button className="secondary" disabled={!personal.ready||personal.busy} onClick={()=>locate(paper.work_id)}>调整我的相关性</button><button onClick={()=>onRead(paper)}>收藏 / 阅读笔记</button></>}</div>
          </article>)}
        </section>
      </div>
    </>}
  </dialog>;
}
