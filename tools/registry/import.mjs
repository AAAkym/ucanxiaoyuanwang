import {readFileSync} from 'node:fs'
import {basename,resolve} from 'node:path'
import {registry} from '../../packages/api/dist/registry.js'
import {parseSheet,equipment} from '../../packages/api/dist/workbook.js'
const path=process.argv[2]
if(!path)throw Error('请指定高校台账 .xlsx 文件')
const batch=await parseSheet(readFileSync(path),basename(path))
const r=registry(resolve('.'),process.env.REGISTRY_PATH)
try {
 const {state,rev}=r.now()
 const user={name:'本机导入',admin:true,codes:[]}
 r.check(batch,user,state)
 const diffs=batch.lines.flatMap(row=>equipment(row).map(x=>x.diff))
 console.log({batch:batch.name,lines:batch.lines.length,schools:new Set(batch.lines.map(x=>x.code)).size,fields:batch.columns.length,issues:batch.lines.map(l=>l.issues),matched:batch.lines.filter(l=>l.place).length,below:diffs.filter(x=>x<0).length,above:diffs.filter(x=>x>0).length,same:diffs.filter(x=>x===0).length})
 if(process.argv.includes('--reference'))console.log(r.ingest(batch,user,rev))
} finally { r.close() }
