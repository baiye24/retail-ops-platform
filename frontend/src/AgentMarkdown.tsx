import type {ReactNode} from 'react';
import './retailops-enhancements.css';

// 经营问答常用 Markdown 子集；通过 React 文本节点渲染，不插入模型生成的 HTML。
function inline(s:string,depth=0):ReactNode[]{
  if(depth>3)return [s];
  const out:ReactNode[]=[];
  const tokens=/`([^`\n]+)`|\*\*([^\n]+?)\*\*|__([^\n]+?)__|~~([^\n]+?)~~|\*([^*\n]+?)\*|\[([^\]\n]+)\]\(([^)\n]+)\)/g;
  let pos=0;for(const m of s.matchAll(tokens)){
    const at=m.index??0;if(at>pos)out.push(s.slice(pos,at));const k=`${depth}-${at}`;
    if(m[1]!==undefined)out.push(<code key={k}>{m[1]}</code>);
    else if(m[2]!==undefined||m[3]!==undefined)out.push(<strong key={k}>{inline(m[2]??m[3],depth+1)}</strong>);
    else if(m[4]!==undefined)out.push(<del key={k}>{inline(m[4],depth+1)}</del>);
    else if(m[5]!==undefined)out.push(<em key={k}>{inline(m[5],depth+1)}</em>);
    else if(m[6]!==undefined){
      // 模型生成的链接保留为文字，不自动导航或加载外部资源。
      out.push(<span key={k}>{m[6]}（{m[7]}）</span>);
    }
    pos=at+m[0].length;
  }
  if(pos<s.length)out.push(s.slice(pos));return out;
}
const cells=(line:string)=>line.trim().replace(/^\|/,'').replace(/\|$/,'').split(/(?<!\\)\|/).map(x=>x.trim().replace(/\\\|/g,'|'));
const divider=(line:string)=>line.includes('-')&&cells(line).every(c=>/^:?-{3,}:?$/.test(c));
const unordered=/^\s*[-+*]\s+(.+)$/;
const ordered=/^\s*\d+[.)]\s+(.+)$/;
const heading=/^\s{0,3}(#{1,6})\s+(.+)$/;
const rule=/^\s{0,3}(?:-{3,}|\*{3,}|_{3,})\s*$/;
const fence=/^\s{0,3}(`{3,}|~{3,})(.*)$/;
function isTable(lines:string[],i:number){return i+1<lines.length&&lines[i].includes('|')&&lines[i+1].includes('|')&&divider(lines[i+1])&&cells(lines[i]).length===cells(lines[i+1]).length;}
function blockStart(lines:string[],i:number){const l=lines[i]??'';return !l.trim()||heading.test(l)||rule.test(l)||fence.test(l)||unordered.test(l)||ordered.test(l)||/^\s*>/.test(l)||isTable(lines,i);}
export default function AgentMarkdown({text}:{text:string|null|undefined}){
  const lines=(text??'').replace(/\r\n?/g,'\n').split('\n'),blocks:ReactNode[]=[];
  for(let i=0;i<lines.length;){
    const line=lines[i],key=i;if(!line.trim()){i++;continue;}
    const f=line.match(fence);if(f){const body:string[]=[];i++;while(i<lines.length&&!lines[i].trimStart().startsWith(f[1]))body.push(lines[i++]);if(i<lines.length)i++;blocks.push(<pre key={key}><code>{body.join('\n')}</code></pre>);continue;}
    const h=line.match(heading);if(h){const Tag=h[1].length<=2?'h3':h[1].length===3?'h4':'h5';blocks.push(<Tag key={key}>{inline(h[2].replace(/\s+#+\s*$/,''))}</Tag>);i++;continue;}
    if(rule.test(line)){blocks.push(<hr key={key}/>);i++;continue;}
    if(isTable(lines,i)){
      const head=cells(line),rows:string[][]=[];i+=2;while(i<lines.length&&lines[i].trim()&&lines[i].includes('|')&&!blockStartExceptTable(lines[i]))rows.push(cells(lines[i++]));
      blocks.push(<div className="agent-md-table" key={key}><table><thead><tr>{head.map((v,j)=><th key={j}>{inline(v)}</th>)}</tr></thead><tbody>{rows.map((r,j)=><tr key={j}>{head.map((_,k)=><td key={k}>{inline(r[k]??'')}</td>)}</tr>)}</tbody></table></div>);continue;
    }
    const listRE=unordered.test(line)?unordered:ordered.test(line)?ordered:null;
    if(listRE){const Tag=listRE===ordered?'ol':'ul';const items:ReactNode[]=[];while(i<lines.length){const m=lines[i].match(listRE);if(!m)break;items.push(<li key={i}>{inline(m[1])}</li>);i++;}blocks.push(<Tag key={key}>{items}</Tag>);continue;}
    if(/^\s*>/.test(line)){const quoted:string[]=[];while(i<lines.length&&/^\s*>/.test(lines[i]))quoted.push(lines[i++].replace(/^\s*>\s?/,''));blocks.push(<blockquote key={key}>{quoted.map((l,j)=><p key={j}>{inline(l)}</p>)}</blockquote>);continue;}
    const paragraph=[line];i++;while(i<lines.length&&!blockStart(lines,i))paragraph.push(lines[i++]);blocks.push(<p key={key}>{paragraph.map((l,j)=><span key={j}>{j>0&&<br/>}{inline(l)}</span>)}</p>);
  }
  return <div className="agent-markdown">{blocks.length?blocks:<p className="muted">暂无文字分析结果。</p>}</div>;
}
function blockStartExceptTable(l:string){return heading.test(l)||fence.test(l)||unordered.test(l)||ordered.test(l)||rule.test(l);}
