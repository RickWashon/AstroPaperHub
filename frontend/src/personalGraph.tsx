import {useEffect,useState} from 'react';
import type {components} from './api';

type Node=components['schemas']['GraphNodeView'];
type Input=components['schemas']['GraphNodeInput'];
type Page=components['schemas']['RelatedPage'];
const empty:Input={revision:0,position:null,judgment:null};
const inputOf=(node:Node|undefined):Input=>node?{revision:node.revision,position:node.position,judgment:node.judgment}:empty;

export function usePersonalGraph(center:number,enabled:boolean) {
  const [nodes,setNodes]=useState<Record<number,Node>>({});
  const [draft,setDraft]=useState<{work_id:number;input:Input}|null>(null);
  const [ready,setReady]=useState(false),[busy,setBusy]=useState(false);
  const [error,setError]=useState(''),[message,setMessage]=useState('');
  const dirty=!!draft&&JSON.stringify(draft.input)!==JSON.stringify(inputOf(nodes[draft.work_id]));
  useEffect(()=>{
    const controller=new AbortController();setNodes({});setDraft(null);setReady(false);setError('');setMessage('');
    if(!enabled)return ()=>controller.abort();
    fetch(`/api/me/graphs/${center}`,{signal:controller.signal}).then(async r=>{
      if(!r.ok)throw new Error(`读取私人图谱失败：HTTP ${r.status}。请重新登录或关闭后重开。`);
      return r.json() as Promise<components['schemas']['PersonalGraphPage']>;
    }).then(page=>{setNodes(Object.fromEntries(page.items.map(n=>[n.work_id,n])));setReady(true);})
      .catch((e:Error)=>{if(!controller.signal.aborted)setError(e.message);});
    return ()=>controller.abort();
  },[center,enabled]);
  function canLeave(){return !busy&&(!dirty||window.confirm('放弃尚未保存的私人图谱调整？'));}
  function select(id:number){
    if(!ready||busy)return false;
    if(draft?.work_id===id)return true;
    if(!canLeave())return false;
    setDraft({work_id:id,input:inputOf(nodes[id])});setError('');setMessage('');return true;
  }
  function change(id:number,values:Partial<Input>){
    setDraft(d=>({work_id:id,input:{...(d?.work_id===id?d.input:inputOf(nodes[id])),...values}}));setMessage('');
  }
  async function write(reset=false){
    if(!draft)return;
    if(reset&&!window.confirm('清除此节点的私人位置与相关性判断，恢复默认显示？'))return;
    setBusy(true);setError('');setMessage('');
    try {
      const url=`/api/me/graphs/${center}/nodes/${draft.work_id}`;
      const response=await fetch(reset?`${url}?revision=${draft.input.revision}`:url,reset?{method:'DELETE'}:
        {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(draft.input)});
      if(response.status===409)throw new Error('私人记录或公开资料已变化，草稿已保留。请关闭后重开核对，再重新编辑。');
      if(!response.ok)throw new Error(`保存私人图谱失败：HTTP ${response.status}，草稿已保留。`);
      const node:Node=await response.json();setNodes(old=>({...old,[node.work_id]:node}));setDraft({work_id:node.work_id,input:inputOf(node)});
      setMessage(reset?'已恢复此节点默认显示':'私人图谱调整已保存');
    } catch(e){setError((e as Error).message);}finally{setBusy(false);}
  }
  return {nodes,draft,ready,busy,dirty,error,message,canLeave,select,change,write};
}

export function PersonalGraphControls({graph,page}:{graph:ReturnType<typeof usePersonalGraph>;page:Page}) {
  const draft=graph.draft;
  const paper=page.items.find(p=>p.work_id===draft?.work_id);
  const basis=paper?{source_version_id:page.source.work_version_id,target_version_id:paper.work_version_id,
    source_input_sha256:page.source.embedding.input_sha256,target_input_sha256:paper.embedding.input_sha256,model_signature:page.model_signature}:null;
  const old=paper?graph.nodes[paper.work_id]:undefined;
  const stale=!!old?.judgment&&(old.judgment_current===false||JSON.stringify(old.judgment.basis)!==JSON.stringify(basis));
  const hidden=Object.values(graph.nodes).filter(node=>(node.position||node.judgment)&&!page.items.some(p=>p.work_id===node.work_id)).length;
  return <section className="personal-graph" aria-label="我的图谱调整">
    <h3>我的图谱调整</h3><p className="muted">只对你可见，不改变公共排名。先点编号选中节点，再拖动或用方向键移动，最后保存。</p>
    {hidden>0&&<p className="muted">另有 {hidden} 条私人记录不在本次近邻中，仍保留并可导出。</p>}
    {!graph.ready&&!graph.error&&<p>正在读取私人调整…</p>}
    {graph.error&&<p role="alert" className="error">{graph.error}</p>}
    {graph.message&&<p role="status">{graph.message}</p>}
    {graph.ready&&!draft&&<p>点击图中编号或“调整我的相关性”开始。</p>}
    {draft&&paper&&basis&&<>
      <p>{paper.title}</p>
      {stale&&<p className="extraction-warning">已存判断依据的资料或模型已变化，需重新核对。单独移动位置不会更新旧判断依据。</p>}
      {old?.judgment&&<details><summary>已存判断依据</summary>
        <p>中心元数据 #{old.judgment.basis.source_version_id} → 关联元数据 #{old.judgment.basis.target_version_id}</p>
        <p className="digest">中心输入：{old.judgment.basis.source_input_sha256}</p><p className="digest">关联输入：{old.judgment.basis.target_input_sha256}</p>
        <p className="digest">模型：{old.judgment.basis.model_signature}</p>
      </details>}
      <label htmlFor="graph-relevance">我的相关性判断</label>
      <select id="graph-relevance" disabled={graph.busy} value={draft.input.judgment?.relevance??''} onChange={e=>graph.change(paper.work_id,{judgment:e.target.value?{
        relevance:e.target.value as 'relevant'|'uncertain'|'not_relevant',reason:draft.input.judgment?.reason??'',basis}:null})}>
        <option value="">尚未判断</option><option value="relevant">与当前论文相关</option><option value="uncertain">待核对</option><option value="not_relevant">对我的研究不相关</option>
      </select>
      {draft.input.judgment&&<><label htmlFor="graph-reason">判断理由（可选，仅自己可见）</label>
        <textarea id="graph-reason" rows={3} maxLength={2000} disabled={graph.busy} value={draft.input.judgment.reason}
          onChange={e=>graph.change(paper.work_id,{judgment:{...draft.input.judgment!,reason:e.target.value,basis}})}/>
        {stale&&<button className="secondary" disabled={graph.busy} onClick={()=>graph.change(paper.work_id,{judgment:{...draft.input.judgment!,basis}})}>按当前资料重新确认判断</button>}
      </>}
      <p className="muted">{draft.input.position?'使用私人位置':'使用默认位置'} · {graph.dirty?'尚未保存':'已与服务器同步'}</p>
      <div className="actions"><button disabled={graph.busy||!graph.dirty} onClick={()=>graph.write()}>保存此节点调整</button>
        <button className="secondary" disabled={graph.busy||(!old?.position&&!old?.judgment)} onClick={()=>graph.write(true)}>恢复此节点默认</button></div>
    </>}
  </section>;
}
