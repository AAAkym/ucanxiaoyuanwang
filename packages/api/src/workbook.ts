import ExcelJS from 'exceljs'
import {createHash} from 'node:crypto'
import {unzipSync} from 'fflate'
import {ApiError} from './api.js'

export const headers:string[] = ["序号","学校","校区名称","学校类别","归属部门","归属网格","校园经理","联系方式","校园网维护人","联系方式","高校信息中心/信息科联系人","联系方式","对应分公司","在校生人数","宿舍楼","教学楼","办公楼","行政楼","综合楼","图书馆","体育场","餐厅","上联局向","上联电路","上联电路带宽","AP维护数量（个）","ONU维护数量（个）","交换机维护数量（个）","AC维护数量（个）","出口网关（个）","BRAS（个）","防火墙（个）","服务器（个）","AP维护数量（个）","ONU维护数量（个）","交换机维护数量（个）","AC维护数量（个）","出口网关（个）","BRAS（个）","防火墙（个）","服务器（个）","固话数量（个）","有线宽带数量（个）","校园网宽带用户数（户）","一级认证","二级认证","5G专网","宏基站","室分","单个租金","电费"]
export const col = (i:number)=> i<26?String.fromCharCode(65+i):'A'+String.fromCharCode(65+i-26)
export type Cell = string | number | null
export interface Line { row:number; values:Cell[]; issues:string[]; code?:string; place?:string }
export interface Batch { name:string; hash:string; date:string; lines:Line[]; columns:string[] }
const fail=(s:string):never=>{throw new ApiError(422,s)}
const clean=(s:string)=>s.normalize('NFKC').replace(/\s+/g,'')
export function numberAt(row:Line,i:number){
 const v=row.values[i]
 if(v===null||v==='')return null
 const x=String(v).normalize('NFKC').trim()
 const s=i>=14&&i<=21?x.replace(i===20?/个$/:/栋$/,'').trim():x
 return /^\d+$/.test(s)&&Number.isSafeInteger(+s)?+s:null
}
export function equipment(line:Line){
 return headers.slice(25,33).map((title,i)=>{
   const plan=numberAt(line,i+25),actual=numberAt(line,i+33)
   return {label:title.replace(/(维护数量)?（个）/,'') ,plan,actual,diff:actual===null||plan===null?null:actual-plan}
 })
}
export async function parseSheet(bytes:Buffer,name:string):Promise<Batch>{
 if(!/\.xlsx$/i.test(name)||bytes.length<4||bytes.length>5e6||bytes.readUInt16LE(0)!==0x4b50)fail('仅支持 5 MB 以内的 .xlsx 文件')
 const wb=new ExcelJS.Workbook()
 try{
   let size=0,count=0
   unzipSync(bytes,{filter:f=>{
     size+=f.originalSize
     if(++count>800||size>30e6||/vbaProject|externalLinks|embeddings|\.\.\//i.test(f.name))fail('附件结构或解压大小超出限制')
     return false
   }})
   await wb.xlsx.load(bytes as any)
 }catch{fail('文件损坏、含外部引用或解压大小超出限制')}
 const sheet=wb.getWorksheet('高校台账')??fail('缺少工作表“高校台账”')
 if(sheet.rowCount>5003||sheet.columnCount>100)fail('请拆分表格，每批最多 5000 行')
 const value=(r:number,c:number):Cell=>{
    const cell=sheet.getCell(r,c)
    if(cell.type===ExcelJS.ValueType.Formula||cell.formula)fail(cell.address+' 含公式，需提供已核对的值')
    if(cell.value==null)return null
    const v=typeof cell.value==='number'?cell.value:cell.text.trim()
    if(String(v).length>1000)fail(cell.address+' 内容过长')
    return v===''?null:v
 }
 const title=(r:number,c:number)=>clean(String(value(r,c)??''))
 const old=title(3,15)==='对应分公司'
 const pos=headers.map((_,i)=>i+1+(old&&i>=14?1:0))
 pos.forEach((c,i)=>{
   if(title(3,c)!==clean(headers[i]))fail(col(c-1)+'3 表头变动，暂停导入，请确认列映射')
   if(i>=25&&i<=42&&(title(1,c)!=='校园网设备信息'||title(2,c)!==(i<33?'设计规划设备数量':'实际安装设备数量')))fail('设备规划 / 实装上级表头不完整，禁止按列猜测')
 })
 for(let c=pos.at(-1)!+1;c<=sheet.columnCount;c++)if(title(3,c))fail('存在未知列 '+col(c-1))
 const lines:Line[]=[]
 for(let r=4;r<=sheet.rowCount;r++){
   const values=pos.map(c=>value(r,c)),issues:string[]=[]
   for(let c=pos.at(-1)!+1;c<=sheet.columnCount;c++)if(value(r,c)!=null)fail('第 '+r+' 行有无表头的数据')
   if(old){
     const b=value(r,15)
     if(values[12]!=null&&b!=null&&values[12]!==b)fail('第 '+r+' 行 M / O 分公司冲突，需核对')
     values[12]??=b
   }
   if(values.every(v=>v==null))continue
   const line:Line={row:r,values,issues}
   if(!values[1]||!values[2])issues.push('缺学校或校区')
   for(let i=13;i<=43;i++){
     if(i>=22&&i<25)continue
     if(values[i]!==null&&numberAt(line,i)===null)issues.push(col(pos[i]-1)+r+' 单位或数值需复核')
   }
   lines.push(line)
 }
 if(!lines.length)fail('表头下没有有效数据')
 return {name:name.split(/[\\/]/).pop()!.slice(0,160),date:new Date().toISOString(),hash:createHash('sha256').update(bytes).digest('hex'),lines,columns:pos.map(i=>col(i-1))}
}
