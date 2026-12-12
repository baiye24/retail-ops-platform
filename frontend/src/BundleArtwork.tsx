import {useState} from 'react';
import './retailops-enhancements.css';
export type BundleArtPart={product_id:number;name:string;quantity:number;sku?:string};
function PartTile({part}:{part:BundleArtPart}){
  const [failed,setFailed]=useState(false);
  const src=part.sku?`/products/${encodeURIComponent(part.sku)}.jpg`:null;
  return <div className="bundle-tile" title={`${part.name} ×${part.quantity}`}>
    {src&&!failed?<img src={src} alt={part.name} onError={()=>setFailed(true)} loading="lazy"/>:<div className="bundle-missing"><span>饮品</span><small>{part.name}</small></div>}
    <span className="bundle-tile-qty">×{part.quantity}</span>
  </div>;
}
/** 一种组成商品一个格子，数量使用角标；不再根据套餐 ID 查找固定图。 */
export default function BundleArtwork({parts}:{parts:BundleArtPart[]}){
  if(!parts.length)return <div className="bundle-artwork empty-bundle">暂无套餐组成</div>;
  const columns=parts.length===1?1:parts.length<=4?2:3;
  const visible=parts.length>9?parts.slice(0,8):parts;
  return <div className="bundle-artwork" style={{gridTemplateColumns:`repeat(${columns},minmax(0,1fr))`}} aria-label="套餐组成商品拼图">
    {visible.map(part=><PartTile key={`${part.product_id}:${part.sku??''}`} part={part}/>)}
    {parts.length>9&&<div className="bundle-missing">另有 {parts.length-8} 种<br/>见套餐组成</div>}
  </div>;
}
