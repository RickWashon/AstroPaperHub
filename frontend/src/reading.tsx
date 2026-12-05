import { lazy, Suspense, useEffect, useRef, useState, type FormEvent } from 'react';
import type { components } from './api';
const Documents=lazy(()=>import('./documents'));
type User = components['schemas']['UserView'];
type ReadingRecord = components['schemas']['ReadingRecord'];
type LibraryPage = components['schemas']['LibraryPage'];
type ReadingInput = components['schemas']['ReadingInput'];
export type SelectedPaper = {work_id:number; title:string; target?:{document_id:number;page:number;anchor_id:number}};

async function request<T>(url:string, options?:RequestInit):Promise<T> {
  const response = await fetch(url, options);
  if (!response.ok) {
    if (response.status === 401) throw new Error('登录已失效，请重新登录。');
    if (response.status === 409) throw new Error('其他窗口已修改此记录。请保留当前草稿，关闭后重新打开以获取最新内容。');
    throw new Error(`请求失败：HTTP ${response.status}，未保存更改。`);
  }
  return response.status === 204 ? undefined as T : response.json();
}

export function Identity({user, onChange}:{user:User|null|undefined; onChange:(user:User|null)=>void}) {
  const [token, setToken] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(()=>{
    const controller = new AbortController();
    fetch('/api/auth/me', {signal:controller.signal}).then(async response=>{
      if (response.status === 401) return null;
      if (!response.ok) throw new Error(`身份查询失败：HTTP ${response.status}`);
      return response.json() as Promise<User>;
    }).then(onChange).catch((e:Error)=>{if (!controller.signal.aborted) setError(e.message);});
    return ()=>controller.abort();
  }, [onChange]);
  async function login(event:FormEvent) {
    event.preventDefault(); setBusy(true); setError('');
    try {
      const result = await request<User>('/api/auth/login', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({token})});
      setToken(''); onChange(result);
    } catch(e) {setError((e as Error).message + ' 邀请码只能使用一次，有效期为24小时。');}
    finally {setBusy(false);}
  }
  async function logout() {
    setBusy(true); setError('');
    try {await request<void>('/api/auth/logout', {method:'POST'}); onChange(null);}
    catch(e) {setError((e as Error).message);} finally {setBusy(false);}
  }
  return <section className="identity" aria-label="登录身份">
    {user ? <div className="identity-row"><p>已登录：<strong>{user.handle}</strong> · 阅读记录仅自己可见</p><button onClick={logout} disabled={busy}>退出登录</button></div>
      : user === undefined ? <p>正在确认登录状态…</p> : <form onSubmit={login}>
        <label>邀请码<input type="password" autoComplete="off" value={token} onChange={e=>setToken(e.target.value.trim())} required minLength={43} maxLength={43} placeholder="粘贴管理员提供的一次性邀请码" /></label>
        <button disabled={busy}>登录私人空间</button>
      </form>}
    {error && <p role="alert" className="error">{error}</p>}
  </section>;
}

export function ReadingEditor({paper, onClose, onSaved}:{paper:SelectedPaper; onClose:()=>void; onSaved:()=>void}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [value, setValue] = useState<ReadingInput|null>(null);
  const [initial, setInitial] = useState('');
  const [documentDirty,setDocumentDirty]=useState(false);
  const [documentBusy,setDocumentBusy]=useState(false);
  const [tags, setTags] = useState('');
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const dirty = documentDirty || (value !== null && JSON.stringify({...value, tags}) !== initial);
  useEffect(()=>{
    dialog.current!.showModal();
    const controller = new AbortController();
    fetch(`/api/me/library/${paper.work_id}`, {signal:controller.signal}).then(async response=>{
      if (response.status === 404) return {reading_status:'to_read', tags:[], note:'', revision:0} as ReadingInput;
      if (!response.ok) throw new Error(`读取私人记录失败：HTTP ${response.status}，请确认已登录。`);
      const record:ReadingRecord = await response.json();
      return {reading_status:record.reading_status, tags:record.tags, note:record.note, revision:record.revision};
    }).then(record=>{setValue(record);setTags(record.tags.join(', '));setInitial(JSON.stringify({...record,tags:record.tags.join(', ')}));})
      .catch((e:Error)=>{if (!controller.signal.aborted) setError(e.message);});
    return ()=>controller.abort();
  }, [paper.work_id]);
  useEffect(()=>{
    const warn = (event:BeforeUnloadEvent)=>{if(dirty){event.preventDefault();event.returnValue='';}};
    window.addEventListener('beforeunload',warn);return ()=>window.removeEventListener('beforeunload',warn);
  }, [dirty]);
  function close() {if(!busy && !documentBusy && (!dirty || window.confirm('尚有未保存的草稿，确认关闭？'))) onClose();}
  async function save(event:FormEvent) {
    event.preventDefault(); if (!value) return; setBusy(true);setError('');setMessage('');
    try {
      const result = await request<ReadingRecord>(`/api/me/library/${paper.work_id}`, {method:'PUT',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({...value,tags:tags.split(/[,，]/).map(t=>t.trim()).filter(Boolean)})});
      const next = {reading_status:result.reading_status,tags:result.tags,note:result.note,revision:result.revision};
      setValue(next);setTags(next.tags.join(', '));setInitial(JSON.stringify({...next,tags:next.tags.join(', ')}));
      setMessage('已保存到我的文献');onSaved();
    } catch(e) {setError((e as Error).message);} finally {setBusy(false);}
  }
  async function remove() {
    if (!value || !window.confirm('移除收藏、论文级私人笔记和标签？已上传的 PDF 和原文证据仍会保留。')) return;
    setBusy(true);setError('');
    try {await request<void>(`/api/me/library/${paper.work_id}?revision=${value.revision}`, {method:'DELETE'});onSaved();onClose();}
    catch(e) {setError((e as Error).message);} finally {setBusy(false);}
  }
  return <dialog ref={dialog} aria-labelledby="reading-title" onCancel={e=>{e.preventDefault();close();}}>
    <div className="identity-row"><h2 id="reading-title">私人阅读记录</h2><button onClick={close} disabled={busy||documentBusy}>关闭</button></div>
    <p>{paper.title}</p><p className="muted">论文级笔记记录整体想法；下方 PDF 证据区可绑定原文页码和引文。内容仅存于私人空间。</p>
    {!value && !error && <p>正在读取…</p>}
    {value && <form className="reading-form" onSubmit={save}>
      <label htmlFor="reading-status">阅读状态</label><select id="reading-status" disabled={busy||documentBusy} value={value.reading_status} onChange={e=>setValue({...value,reading_status:e.target.value as ReadingInput['reading_status']})}>
        <option value="to_read">待读</option><option value="reading">在读</option><option value="read">已读</option>
      </select>
      <label>标签（逗号分隔，最多20个）<input disabled={busy||documentBusy} value={tags} onChange={e=>setTags(e.target.value)} maxLength={820}/></label>
      <label htmlFor="reading-note">私人笔记</label><textarea id="reading-note" disabled={busy||documentBusy} rows={8} maxLength={20000} value={value.note} onChange={e=>setValue({...value,note:e.target.value})} placeholder="记录问题、观点与需要回到原文核查的证据" />
      <div className="actions"><button disabled={busy||documentBusy}>保存到我的文献</button>{value.revision > 0 && <button type="button" className="secondary" disabled={busy||documentBusy} onClick={remove}>移除收藏与笔记</button>}</div>
    </form>}
    {message && <p role="status">{message}</p>}{error && <p role="alert" className="error">{error}</p>}
    {value && (value.revision > 0 || paper.target) && <Suspense fallback={<p>正在加载文档工具…</p>}><Documents workId={paper.work_id} target={paper.target} onDirtyChange={setDocumentDirty} onBusyChange={setDocumentBusy}/></Suspense>}
  </dialog>;
}

export function PersonalLibrary({revision, onSelect, onRelated, onCitations}:{revision:number; onSelect:(paper:SelectedPaper)=>void; onRelated:(workId:number)=>void; onCitations:(workId:number)=>void}) {
  const [page,setPage] = useState<LibraryPage|null>(null);
  const [status,setStatus] = useState('');
  const [offset,setOffset] = useState(0);
  const [error,setError] = useState('');
  useEffect(()=>{
    const controller = new AbortController();setPage(null);setError('');
    const params = new URLSearchParams({offset:String(offset)});if(status) params.set('reading_status',status);
    request<LibraryPage>(`/api/me/library?${params}`, {signal:controller.signal}).then(setPage)
      .catch((e:Error)=>{if(!controller.signal.aborted)setError(e.message);});
    return ()=>controller.abort();
  }, [revision,status,offset]);
  async function exportRecords() {
    try {
      const data = await request<components['schemas']['LibraryExport']>('/api/me/library/export');
      const url = URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
      const link = document.createElement('a');link.href=url;link.download='astropaperhub-library.json';link.click();URL.revokeObjectURL(url);
    } catch(e) {setError((e as Error).message);}
  }
  return <section aria-label="我的文献">
    <div className="library-tools"><label htmlFor="reading-filter">按阅读状态筛选</label><select id="reading-filter" value={status} onChange={e=>{setStatus(e.target.value);setOffset(0);}}>
      <option value="">全部状态</option><option value="to_read">待读</option><option value="reading">在读</option><option value="read">已读</option></select>
      <button onClick={exportRecords}>导出我的记录</button></div>
    {error && <p role="alert" className="error">{error}</p>}
    {!page && !error && <p>正在加载私人文献…</p>}
    {page && <><p>{page.total} 篇私人收藏</p>{page.total === 0 && <p>还没有符合条件的收藏。可到“发现论文”选择论文，保存阅读记录。</p>}
      {page.items.map(item=><article key={item.work_id}>
        <div className="meta"><span>{{to_read:'待读',reading:'在读',read:'已读'}[item.reading_status]}</span><span>{item.tags.join(' · ')}</span></div>
        <h2><a href={item.source_url} target="_blank" rel="noreferrer">{item.title}</a></h2>
        <p className="note-preview">{item.note || '尚未记录笔记'}</p>
        <div className="actions"><button onClick={()=>onSelect(item)}>编辑阅读记录</button><button className="secondary" onClick={()=>onRelated(item.work_id)}>查看语义关联</button><button className="secondary" onClick={()=>onCitations(item.work_id)}>查看引文关系</button></div>
      </article>)}
      <nav aria-label="私人文献分页"><button disabled={offset===0} onClick={()=>setOffset(Math.max(0,offset-20))}>上一页</button><button disabled={offset+page.limit>=page.total} onClick={()=>setOffset(offset+20)}>下一页</button></nav>
    </>}
  </section>;
}
