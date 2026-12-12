import {useEffect,useRef,useState} from 'react';
import type {FormEvent} from 'react';
import {api} from './api';
import type {User} from './api';
import './retailops-enhancements.css';

const AVATAR_PREFIX='data:image/jpeg;base64,';
const MAX_FILE=8*1024*1024;
const MAX_AVATAR=180000;
export function Avatar({user,small=false}:{user:Pick<User,'display_name'|'avatar_data_url'>;small?:boolean}) {
  const [broken,setBroken]=useState(false);
  useEffect(()=>setBroken(false),[user.avatar_data_url]);
  const src=user.avatar_data_url;
  return <span className={`avatar profile-avatar${small?' small':''}`} aria-label={`${user.display_name}的头像`}>
    {src?.startsWith(AVATAR_PREFIX)&&!broken?<img src={src} alt="" onError={()=>setBroken(true)}/>:Array.from(user.display_name.trim())[0]??'U'}
  </span>;
}

/** 将本地图片转为小尺寸 JPEG；不上传原始文件、EXIF 或外部链接。 */
async function prepareAvatar(file:File):Promise<string>{
  if(!['image/jpeg','image/png','image/webp'].includes(file.type))throw new Error('请选择 JPG、PNG 或 WebP 图片。');
  if(file.size>MAX_FILE)throw new Error('原始图片不能超过 8 MB。');
  const url=URL.createObjectURL(file);
  try {
    const img=new Image();
    await new Promise<void>((resolve,reject)=>{img.onload=()=>resolve();img.onerror=()=>reject(new Error('图片无法读取，请选择有效图片。'));img.src=url;});
    if(!img.naturalWidth||!img.naturalHeight)throw new Error('图片尺寸无效。');
    const size=256,canvas=document.createElement('canvas');canvas.width=size;canvas.height=size;
    const ctx=canvas.getContext('2d');if(!ctx)throw new Error('浏览器无法处理图片。');
    const side=Math.min(img.naturalWidth,img.naturalHeight);
    ctx.fillStyle='#ffffff';ctx.fillRect(0,0,size,size);
    ctx.drawImage(img,(img.naturalWidth-side)/2,(img.naturalHeight-side)/2,side,side,0,0,size,size);
    const data=canvas.toDataURL('image/jpeg',0.82);
    if(!data.startsWith(AVATAR_PREFIX)||data.length>MAX_AVATAR)throw new Error('压缩后的头像过大，请选择其他图片。');
    return data;
  }finally{URL.revokeObjectURL(url);}
}

export function EditProfileButton({token,user,onSaved,kind='link'}:{token:string;user:User;onSaved:(user:User)=>void;kind?:'link'|'secondary'}){
  const [open,setOpen]=useState(false);
  return <><button type="button" className={kind} onClick={()=>setOpen(true)}>编辑个人资料</button>{open&&<ProfileDialog token={token} user={user} onSaved={onSaved} onClose={()=>setOpen(false)}/>}</>;
}
function ProfileDialog({token,user,onSaved,onClose}:{token:string;user:User;onSaved:(user:User)=>void;onClose:()=>void}){
  const dialog=useRef<HTMLDialogElement>(null);
  const [name,setName]=useState(user.display_name),[avatar,setAvatar]=useState<string|null>(user.avatar_data_url??null);
  const [busy,setBusy]=useState(false),[reading,setReading]=useState(false),[error,setError]=useState('');
  useEffect(()=>{dialog.current?.showModal();},[]);
  async function choose(file:File|undefined){if(!file||busy||reading)return;setReading(true);setError('');try{setAvatar(await prepareAvatar(file));}catch(e){setError(e instanceof Error?e.message:'无法读取图片。');}finally{setReading(false);}}
  async function save(e:FormEvent){e.preventDefault();if(busy||reading)return;const display_name=name.trim();if(!display_name||Array.from(display_name).length>80){setError('昵称长度应为 1–80 个字符。');return;}setBusy(true);setError('');try{const updated=await api<User>('/auth/me',token,{method:'PATCH',body:{display_name,avatar_data_url:avatar}});onSaved(updated);onClose();}catch(e){setError(e instanceof Error?e.message:'保存失败，请重试。');}finally{setBusy(false);}}
  return <dialog className="profile-dialog" ref={dialog} aria-labelledby="profile-title" onCancel={e=>{e.preventDefault();if(!busy&&!reading)onClose();}}>
    <form onSubmit={save}>
      <div className="section-head"><h2 id="profile-title">编辑个人资料</h2><button type="button" className="link" disabled={busy||reading} onClick={onClose}>关闭</button></div>
      <div className="profile-preview"><Avatar user={{display_name:name||user.display_name,avatar_data_url:avatar}}/><div><strong>头像预览</strong><p className="fine">JPG、PNG、WebP，自动裁剪为 256 × 256。</p></div></div>
      <label>选择头像<input type="file" accept="image/jpeg,image/png,image/webp" disabled={busy||reading} onChange={e=>{void choose(e.target.files?.[0]);e.target.value='';}}/></label>
      <button type="button" className="link" disabled={busy||reading||!avatar} onClick={()=>setAvatar(null)}>移除头像，使用昵称首字</button>
      <label>昵称<input autoComplete="nickname" required maxLength={80} value={name} onChange={e=>setName(e.target.value)} disabled={busy}/></label>
      <p className="fine">登录邮箱和权限保持不变；修改的是当前账号的显示名称。</p>
      {error&&<p className="notice" role="alert">{error}</p>}
      <div className="actions"><button type="button" className="secondary" onClick={onClose} disabled={busy||reading}>取消</button><button className="primary" disabled={busy||reading}>{reading?'处理图片中…':busy?'保存中…':'保存资料'}</button></div>
    </form>
  </dialog>;
}
export function AccountControls({token,user,onSaved,onLogout,roleLabel}:{token:string;user:User;onSaved?:(u:User)=>void;onLogout:()=>void;roleLabel:string}){
  return <div className="user account-controls"><Avatar user={user} small/><div className="account-name"><b title={user.display_name}>{user.display_name}</b><small>{roleLabel}</small></div>{onSaved&&<EditProfileButton token={token} user={user} onSaved={onSaved}/>}<button type="button" className="link" onClick={onLogout}>退出</button></div>;
}
