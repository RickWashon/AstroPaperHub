import { useEffect, useRef, useState, type FormEvent } from 'react';
import type { components } from './api';
import type { SelectedPaper } from './reading';
type Claim=components['schemas']['ClaimDetail'];
type ClaimPage=components['schemas']['ClaimPage'];
type Source=components['schemas']['EvidenceSource'];
type SourcePage=components['schemas']['EvidenceSourcePage'];
type Evidence=components['schemas']['EvidenceView'];
type Kind=components['schemas']['EvidenceInput']['kind'];
const labels:Record<Kind,string>={supports:'支持',contradicts:'反驳',related:'相关'};
async function api<T>(url:string,options?:RequestInit):Promise<T> {
  const response=await fetch(url,options);
  if(!response.ok) {
    const detail=await response.json();
    throw new Error(`HTTP ${response.status}：${typeof detail.detail==='string'?detail.detail:'请求未通过校验'}${response.status===409?'。请保留草稿，关闭并重新打开以读取最新记录。':''}`);
  }
  return response.status===204?undefined as T:response.json();
}
const json=(method:string,body:unknown)=>({method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});

function SourceSummary({source,onSource}:{source:Source;onSource:(paper:SelectedPaper)=>void}) {
  return <><h4>{source.title}</h4><p>{source.filename} · 第 {source.page} 页 · {source.quote?'文本锚点':'页码锚点'}</p>
    <p className="digest">SHA256：{source.sha256}</p>{source.quote&&<blockquote>{source.quote}</blockquote>}
    <p className="note-preview">{source.note}</p><button type="button" onClick={()=>onSource({work_id:source.work_id,title:source.title,
      target:{document_id:source.document_asset_id,page:source.page,anchor_id:source.id}})}>打开证据原文</button></>;
}

function ClaimEditor({id,onClose,onSaved,onSource}:{id:number|null;onClose:()=>void;onSaved:()=>void;onSource:(paper:SelectedPaper)=>void}) {
  const dialog=useRef<HTMLDialogElement>(null);
  const [claim,setClaim]=useState<Claim|null>(null);
  const [body,setBody]=useState('');
  const [source,setSource]=useState<Source|null>(null);
  const [editing,setEditing]=useState<Evidence|null>(null);
  const [kind,setKind]=useState<Kind>('supports');
  const [reason,setReason]=useState('');
  const [query,setQuery]=useState('');
  const [filter,setFilter]=useState({q:'',offset:0});
  const [sources,setSources]=useState<SourcePage|null>(null);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const dirty=body!==(claim?.body??'') || !!reason || !!source;
  useEffect(()=>{
    dialog.current!.showModal();
    const controller=new AbortController();
    if(id!==null)api<Claim>(`/api/me/claims/${id}`,{signal:controller.signal}).then(value=>{setClaim(value);setBody(value.body);})
      .catch((e:Error)=>{if(!controller.signal.aborted)setError(e.message);});
    return ()=>controller.abort();
  },[id]);
  useEffect(()=>{
    const warn=(event:BeforeUnloadEvent)=>{if(dirty){event.preventDefault();event.returnValue='';}};
    window.addEventListener('beforeunload',warn);return ()=>window.removeEventListener('beforeunload',warn);
  },[dirty]);
  useEffect(()=>{
    if(!claim)return;
    const controller=new AbortController();setSources(null);
    api<SourcePage>(`/api/me/evidence-anchors?${new URLSearchParams({q:filter.q,offset:String(filter.offset)})}`,{signal:controller.signal})
      .then(setSources).catch((e:Error)=>{if(!controller.signal.aborted)setError(e.message);});
    return ()=>controller.abort();
  },[!!claim,filter]);
  function close(){if(!busy&&(!dirty||window.confirm('研究主张或关联理由尚未保存，确认关闭？')))onClose();}
  function accept(value:Claim){setClaim(value);onSaved();}
  async function save(event:FormEvent){
    event.preventDefault();setBusy(true);setError('');
    try {
      const value=await api<Claim>(claim?`/api/me/claims/${claim.id}`:'/api/me/claims',json(claim?'PUT':'POST',claim?{body,revision:claim.revision}:{body}));
      accept(value);setBody(value.body);
    }catch(e){setError((e as Error).message);}finally{setBusy(false);}
  }
  function choose(value:Source,relation:Evidence|null=null){
    if(reason&&!window.confirm('关联理由尚未保存，确认放弃？'))return;
    setSource(value);setEditing(relation);setKind(relation?.kind??'supports');setReason(relation?.reason??'');
  }
  async function saveEvidence(event:FormEvent){
    event.preventDefault();if(!claim||!source)return;setBusy(true);setError('');
    try {
      accept(await api<Claim>(`/api/me/claims/${claim.id}/evidence${editing?`/${editing.id}`:''}`,
        json(editing?'PUT':'POST',{revision:claim.revision,kind,reason,...(editing?{}:{anchor_id:source.id})})));
      setSource(null);setEditing(null);setReason('');
    }catch(e){setError((e as Error).message);}finally{setBusy(false);}
  }
  async function remove(relation?:Evidence){
    if(!claim||!window.confirm(relation?'解除此证据关系？原文锚点仍保留。':'删除主张及其全部证据关系？原文锚点仍保留。'))return;
    setBusy(true);setError('');
    try {
      const value=await api<Claim>(`/api/me/claims/${claim.id}${relation?`/evidence/${relation.id}`:''}?revision=${claim.revision}`,{method:'DELETE'});
      if(relation){accept(value);if(editing?.id===relation.id){setEditing(null);setSource(null);setReason('');}}
      else {onSaved();onClose();}
    }catch(e){setError((e as Error).message);}finally{setBusy(false);}
  }
  return <dialog className="claim-dialog" ref={dialog} aria-labelledby="claim-title" onCancel={e=>{e.preventDefault();close();}}>
    <div className="identity-row"><h2 id="claim-title">私人研究主张</h2><button onClick={close} disabled={busy}>关闭主张</button></div>
    <p className="muted">支持、反驳与相关均为你的判断，不代表来源核验或科学结论认证。内容仅自己可见。</p>
    {error&&<p role="alert" className="error">{error}</p>}
    {id!==null&&!claim?<p>正在读取研究主张…</p>:<>
    <form className="reading-form" onSubmit={save}><label htmlFor="claim-body">研究主张</label><textarea id="claim-body" required maxLength={20000} rows={3} value={body} disabled={busy} onChange={e=>setBody(e.target.value)}/>
      <div className="actions"><button disabled={busy||!body.trim()}>{claim?'保存主张修改':'建立研究主张'}</button>{claim&&<button type="button" disabled={busy} onClick={()=>remove()}>删除主张</button>}</div></form>
    {claim&&<div className="claim-workspace"><section aria-label="主张证据关系"><h3>已关联证据（{claim.evidence.length}）</h3>
      {claim.evidence.length===0&&<p>尚无证据关系。可从右侧选择已经保存的原文锚点。</p>}
      {claim.evidence.map(item=><article className="claim-evidence" key={item.id}><strong>{labels[item.kind]}</strong>
        <p className="note-preview">判断理由：{item.reason}</p><SourceSummary source={item.source} onSource={onSource}/>
        <div className="actions"><button disabled={busy} onClick={()=>choose(item.source,item)}>修改判断</button><button disabled={busy} onClick={()=>remove(item)}>解除关系</button></div>
      </article>)}
    </section><section aria-label="选择原文证据"><h3>从私人原文锚点关联</h3>
      {source&&<form className="reading-form evidence-link-form" onSubmit={saveEvidence}>
        <p>已选择：{source.title} · 第 {source.page} 页 · {source.sha256.slice(0,12)}</p>
        <label htmlFor="claim-kind">证据关系</label><select id="claim-kind" value={kind} disabled={busy} onChange={e=>setKind(e.target.value as Kind)}>{Object.entries(labels).map(([key,value])=><option key={key} value={key}>{value}</option>)}</select>
        <label htmlFor="claim-reason">判断理由</label><textarea id="claim-reason" required rows={3} maxLength={4000} value={reason} disabled={busy} onChange={e=>setReason(e.target.value)}/>
        <div className="actions"><button disabled={busy||!reason.trim()}>{editing?'保存判断修改':'关联到主张'}</button><button type="button" disabled={busy} onClick={()=>{if(!reason||window.confirm('放弃未保存的关联理由？')){setSource(null);setEditing(null);setReason('');}}}>取消关联编辑</button></div>
      </form>}
      <form onSubmit={e=>{e.preventDefault();setFilter({q:query,offset:0});}}><label>按证据论文标题筛选<input maxLength={200} value={query} onChange={e=>setQuery(e.target.value)}/></label><button>筛选锚点</button></form>
      {!sources&&<p>正在读取私人锚点…</p>}{sources&&<><p>{sources.total} 个原文锚点；需要更多证据时，到“我的文献”上传 PDF 并保存原文证据。</p>
        {sources.items.map(item=><article className="anchor-candidate" key={item.id}><SourceSummary source={item} onSource={onSource}/>
          <button disabled={busy||claim.evidence.some(e=>e.source.id===item.id)} onClick={()=>choose(item)}>{claim.evidence.some(e=>e.source.id===item.id)?'已关联':'选择此锚点'}</button></article>)}
        <nav aria-label="锚点分页"><button disabled={filter.offset===0} onClick={()=>setFilter({...filter,offset:Math.max(0,filter.offset-20)})}>上一页</button><button disabled={filter.offset+sources.limit>=sources.total} onClick={()=>setFilter({...filter,offset:filter.offset+20})}>下一页</button></nav></>}
    </section></div>}</>}
  </dialog>;
}

export function Claims({onSource}:{onSource:(paper:SelectedPaper)=>void}) {
  const [page,setPage]=useState<ClaimPage|null>(null);
  const [offset,setOffset]=useState(0);
  const [revision,setRevision]=useState(0);
  const [selected,setSelected]=useState<{id:number|null}|null>(null);
  const [error,setError]=useState('');
  useEffect(()=>{
    const controller=new AbortController();setError('');setPage(null);
    api<ClaimPage>(`/api/me/claims?offset=${offset}`,{signal:controller.signal}).then(setPage)
      .catch((e:Error)=>{if(!controller.signal.aborted)setError(e.message);});
    return ()=>controller.abort();
  },[offset,revision]);
  return <section aria-label="我的研究主张"><div className="identity-row"><h2>研究主张与跨文献证据</h2><button onClick={()=>setSelected({id:null})}>新建主张</button></div>
    <p>把多篇论文的原文证据连接到一个研究问题或判断。主张、理由和原文出处随“我的文献”中的记录一起导出。</p>
    {error&&<p role="alert" className="error">{error}</p>}{page&&<><p>{page.total} 条私人主张</p>
      {page.items.map(item=><article key={item.id}><p className="note-preview">{item.body}</p><button onClick={()=>setSelected({id:item.id})}>查看主张与证据</button></article>)}
      <nav aria-label="主张分页"><button disabled={offset===0} onClick={()=>setOffset(Math.max(0,offset-20))}>上一页</button><button disabled={offset+page.limit>=page.total} onClick={()=>setOffset(offset+20)}>下一页</button></nav></>}
    {selected&&<ClaimEditor key={selected.id??'new'} id={selected.id} onClose={()=>setSelected(null)} onSaved={()=>setRevision(v=>v+1)} onSource={onSource}/>}
  </section>;
}
