import { useEffect, useRef, useState, type FormEvent } from 'react';
import { getDocument, GlobalWorkerOptions, type PDFDocumentProxy } from 'pdfjs-dist';
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import type { components } from './api';
import type { SelectedPaper } from './reading';
GlobalWorkerOptions.workerSrc=workerUrl;
type Document=components['schemas']['DocumentView'];
type Anchor=components['schemas']['AnchorView'];
type Page=components['schemas']['PageView'];

async function api<T>(url:string,options?:RequestInit):Promise<T> {
  const response=await fetch(url,options);
  if(!response.ok) {
    const detail=await response.json();
    throw new Error(`HTTP ${response.status}：${typeof detail.detail==='string'?detail.detail:'请求未通过校验'}`);
  }
  return response.status===204?undefined as T:response.json();
}

function PdfPage({documentId,page}:{documentId:number;page:number}) {
  const canvas=useRef<HTMLCanvasElement>(null);
  const [pdf,setPdf]=useState<PDFDocumentProxy|null>(null);
  const [error,setError]=useState('');
  const [renderedPage,setRenderedPage]=useState<number|null>(null);
  const rendered=renderedPage===page;
  useEffect(()=>{
    let disposed=false;
    const controller=new AbortController();
    let loading:ReturnType<typeof getDocument>|undefined;
    setPdf(null);setError('');
    fetch(`/api/me/documents/${documentId}/file`,{signal:controller.signal}).then(async response=>{
      if(!response.ok)throw new Error(`文件读取失败：HTTP ${response.status}`);
      const bytes=new Uint8Array(await response.arrayBuffer());
      if(disposed)return;
      loading=getDocument({data:bytes,useSystemFonts:true});
      const result=await loading.promise;
      if(!disposed)setPdf(result);
    }).catch((e:Error)=>{if(!disposed)setError(e.message);});
    return ()=>{disposed=true;controller.abort();void loading?.destroy();};
  },[documentId]);
  useEffect(()=>{
    let disposed=false;
    let render:ReturnType<Awaited<ReturnType<PDFDocumentProxy['getPage']>>['render']>|undefined;
    setRenderedPage(null);
    if(pdf)pdf.getPage(page).then(async sheet=>{
      if(disposed)return;
      const viewport=sheet.getViewport({scale:1.3});
      const target=canvas.current!;target.width=viewport.width;target.height=viewport.height;
      render=sheet.render({canvas:target,viewport});
      await render.promise;if(!disposed)setRenderedPage(page);
    }).catch((e:Error)=>{if(!disposed)setError(e.message);});
    return ()=>{disposed=true;render?.cancel();};
  },[pdf,page]);
  return <div className="pdf-view">{error&&<p role="alert" className="error">{error}</p>}
    {!rendered&&!error&&<p>正在绘制原文页…</p>}<canvas ref={canvas} aria-label={`PDF 第 ${page} 页`} data-rendered={rendered}/></div>;
}

export default function Documents({workId,target,onDirtyChange,onBusyChange}:{workId:number;target?:SelectedPaper['target'];onDirtyChange:(dirty:boolean)=>void;onBusyChange:(busy:boolean)=>void}) {
  const workspace=useRef<HTMLDivElement>(null);
  const [assets,setAssets]=useState<Document[]>([]);
  const [selected,setSelected]=useState<number|null>(target?.document_id??null);
  const [page,setPage]=useState(target?.page??1);
  const [pageData,setPageData]=useState<Page|null>(null);
  const [anchors,setAnchors]=useState<Anchor[]>([]);
  const [selection,setSelection]=useState<{text_start:number;text_end:number;quote:string}|null>(null);
  const [editing,setEditing]=useState<Anchor|null>(null);
  const [note,setNote]=useState('');
  const [rights,setRights]=useState(false);
  const [file,setFile]=useState<File|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [message,setMessage]=useState('');
  const [revision,setRevision]=useState(0);
  useEffect(()=>{onDirtyChange(note.length>0);return ()=>onDirtyChange(false);},[note,onDirtyChange]);
  useEffect(()=>{onBusyChange(busy);return ()=>onBusyChange(false);},[busy,onBusyChange]);
  const asset=assets.find(item=>item.id===selected);
  useEffect(()=>{
    if(asset?.id===target?.document_id)workspace.current?.scrollIntoView({block:'start'});
  },[asset?.id,target]);
  useEffect(()=>{
    const controller=new AbortController();
    api<Document[]>(`/api/me/library/${workId}/documents`,{signal:controller.signal}).then(setAssets)
      .catch((e:Error)=>{if(!controller.signal.aborted)setError(e.message);});
    return ()=>controller.abort();
  },[workId,revision]);
  useEffect(()=>{
    setPageData(null);setAnchors([]);setSelection(null);setError('');
    if(selected===null)return;
    const controller=new AbortController();
    Promise.all([
      api<Page>(`/api/me/documents/${selected}/pages/${page}`,{signal:controller.signal}),
      api<Anchor[]>(`/api/me/documents/${selected}/anchors`,{signal:controller.signal})
    ]).then(([data,items])=>{setPageData(data);setAnchors(items);})
      .catch((e:Error)=>{if(!controller.signal.aborted)setError(e.message);});
    return ()=>controller.abort();
  },[selected,page,revision]);
  async function upload(event:FormEvent) {
    event.preventDefault();if(!file||!discardDraft())return;setBusy(true);setError('');setMessage('');
    try {
      const params=new URLSearchParams({filename:file.name,rights_confirmed:String(rights)});
      const result=await api<Document>(`/api/me/library/${workId}/documents?${params}`,{method:'POST',headers:{'Content-Type':'application/pdf'},body:file});
      setSelected(result.id);setPage(1);setEditing(null);setNote('');setRevision(v=>v+1);setMessage('PDF 已存入私人空间；相同内容不会重复建档。');
    } catch(e) {setError((e as Error).message);} finally{setBusy(false);}
  }
  function discardDraft() {return !note || window.confirm('证据笔记尚未保存，确认放弃草稿？');}
  function selectDocument(id:number) {
    if(!discardDraft())return;
    setSelected(id);setPage(1);setEditing(null);setNote('');setMessage('');
  }
  function jump(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const target=Number(new FormData(event.currentTarget).get('page'));
    if(target===page)return;
    if(discardDraft()){setNote('');setPage(target);}else event.currentTarget.reset();
  }
  async function save(event:FormEvent) {
    event.preventDefault();if(!asset||!pageData||pageData.page!==page||pageData.document_id!==asset.id)return;setBusy(true);setError('');setMessage('');
    try {
      if(editing)await api<Anchor>(`/api/me/anchors/${editing.id}`,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({note,revision:editing.revision})});
      else await api<Anchor>(`/api/me/documents/${asset.id}/anchors`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({page,note,...selection})});
      setEditing(null);setNote('');setSelection(null);setRevision(v=>v+1);setMessage('证据笔记已保存，锚点绑定此文件版本。');
    } catch(e){setError((e as Error).message);}finally{setBusy(false);}
  }
  async function remove(anchor:Anchor) {
    if(!window.confirm('删除这条原文锚点和证据笔记？'))return;
    setError('');setBusy(true);
    try {await api<void>(`/api/me/anchors/${anchor.id}`,{method:'DELETE'});setRevision(v=>v+1);if(editing?.id===anchor.id){setEditing(null);setNote('');}}
    catch(e){setError((e as Error).message);}finally{setBusy(false);}
  }
  return <section className="documents" aria-label="私人PDF与证据">
    <h3>私人 PDF 与原文证据</h3><p className="muted">文件由你关联到这篇论文。哈希确定上传文件版本，不代表已核实 arXiv 或出版社版本。</p>
    <form className="reading-form" onSubmit={upload}>
      <label htmlFor="private-pdf">上传 PDF（最多20 MiB、300页）</label><input id="private-pdf" type="file" accept="application/pdf,.pdf" disabled={busy} onChange={e=>{setFile(e.target.files?.[0]??null);setRights(false);}}/>
      <label className="check"><input type="checkbox" checked={rights} onChange={e=>setRights(e.target.checked)} disabled={busy}/>我有权上传此文件，仅存入我的私人空间</label>
      <button disabled={busy||!file||!rights}>导入私人 PDF</button>
    </form>
    {assets.length>0&&<><label htmlFor="document-version">已上传的文档版本</label><select id="document-version" value={selected??''} disabled={busy} onChange={e=>selectDocument(Number(e.target.value))}>
      <option value="" disabled>选择一个文件版本</option>{assets.map(doc=><option key={doc.id} value={doc.id}>{doc.filename} · {doc.sha256.slice(0,12)} · {doc.page_count}页</option>)}
    </select></>}
    {asset&&<><p className="digest">内容 SHA256：{asset.sha256}</p><a href={`/api/me/documents/${asset.id}/file`}>下载原文件</a>
      {asset.extraction_warnings.length>0&&<details className="extraction-warning"><summary>文字提取有警告，请对照原页核查</summary><ul>{asset.extraction_warnings.map((warning,i)=><li key={i}>{warning}</li>)}</ul></details>}
      <div className="document-workspace" ref={workspace}><div className="document-page">
      <nav aria-label="PDF页码"><button disabled={busy||page===1||!!editing} onClick={()=>{if(discardDraft()){setNote('');setPage(p=>p-1);}}}>前一页</button><span>第 {page} / {asset.page_count} 页</span><button disabled={busy||page===asset.page_count||!!editing} onClick={()=>{if(discardDraft()){setNote('');setPage(p=>p+1);}}}>后一页</button>
        <form className="page-jump" onSubmit={jump}><input key={page} aria-label="跳转到PDF页码" name="page" type="number" min={1} max={asset.page_count} defaultValue={page} required disabled={busy||!!editing}/><button disabled={busy||!!editing}>跳页</button></form>
      </nav>
      <PdfPage key={asset.id} documentId={asset.id} page={page}/>
      </div><aside className="document-evidence" aria-label="原文证据笔记">
      {pageData&&pageData.page===page&&pageData.document_id===asset.id&&<><label htmlFor="page-text">本页提取文字（选中文字建立精确引文）</label><textarea id="page-text" data-page={pageData.page} readOnly rows={5} value={pageData.text} onSelect={e=>{
        if(editing)return;const {selectionStart:start,selectionEnd:end,value}=e.currentTarget;
        setSelection(start===end?null:{text_start:[...value.slice(0,start)].length,text_end:[...value.slice(0,end)].length,quote:value.slice(start,end)});
      }}/>{!pageData.text&&<p>本页未提取到文字，可能是扫描页；可使用页码锚点，当前不做 OCR。</p>}
      <form className="reading-form" onSubmit={save}>
        <p className="quote-preview">{editing?'编辑已有证据笔记（原锚点保持不变）':selection?`引文：${selection.quote}`:`将建立第 ${page} 页的页码锚点`}</p>
        <label htmlFor="evidence-note">证据笔记</label><textarea id="evidence-note" rows={3} value={note} disabled={busy} required maxLength={20000} onChange={e=>setNote(e.target.value)}/>
        <div className="actions"><button disabled={busy}>{editing?'保存证据修改':'保存原文证据'}</button>{editing&&<button type="button" disabled={busy} onClick={()=>{setEditing(null);setNote('');}}>取消编辑</button>}</div>
      </form></>}
      <h4>此文件版本的证据笔记（{anchors.length}）</h4>{anchors.map(anchor=><div className="evidence" data-target={anchor.id===target?.anchor_id} key={anchor.id}>
        <strong>第 {anchor.page} 页 · {anchor.quote?'文本锚点':'页码锚点'}</strong>{anchor.quote&&<blockquote>{anchor.quote}</blockquote>}<p className="note-preview">{anchor.note}</p>
        <div className="actions"><button disabled={busy} onClick={()=>{if(discardDraft()){workspace.current?.scrollIntoView({block:'start'});setPage(anchor.page);setSelection(null);setEditing(null);setNote('');}}}>回到原页</button>
        <button disabled={busy} onClick={()=>{if(discardDraft()){workspace.current?.scrollIntoView({block:'start'});setPage(anchor.page);setSelection(null);setEditing(anchor);setNote(anchor.note);}}}>编辑证据笔记</button><button disabled={busy} onClick={()=>remove(anchor)}>删除证据</button></div>
      </div>)}
      </aside></div>
    </>}
    {message&&<p role="status">{message}</p>}{error&&<p role="alert" className="error">{error}</p>}
  </section>;
}
