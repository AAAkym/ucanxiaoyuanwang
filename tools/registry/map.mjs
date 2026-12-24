// Local ODbL map inventory. Preserve OSM attribution and never treat map objects as service units.
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs'
import {PMTiles} from 'pmtiles'
import {VectorTile} from '@mapbox/vector-tile'
import Pbf from 'pbf'
const buf=readFileSync('public/map/zhengzhou.pmtiles')
const pm=new PMTiles({getKey:()=>'local',getBytes:async(o,n)=>({data:buf.buffer.slice(buf.byteOffset+o,buf.byteOffset+o+n)})})
const crd=(lon,lat,z)=>[Math.floor((lon+180)/360*2**z),Math.floor((1-Math.asinh(Math.tan(lat*Math.PI/180))/Math.PI)*2**(z-1))]
const hits=[], buildings=[]
async function scan(z,collect){
 const [west,north]=crd(112.7,35,z),[east,south]=crd(114.25,34.25,z)
 for(let x=west;x<=east;x++)for(let y=north;y<=south;y++){
  const src=await pm.getZxy(z,x,y)
  if(!src)continue
  const {layers}=new VectorTile(new Pbf(new Uint8Array(src.data)))
  for(const k of collect?['buildings']:['pois','landuse','places']){
   const l=layers[k];if(!l)continue
   for(let i=0;i<l.length;i++){
    const f=l.feature(i), p=f.properties
    if(!collect && !(k==='landuse' && ['college','school','university'].includes(p.kind)) && !/学院|大学|高等专科|职业技术|大专|专科学校/.test(String(p.name)))continue
    const g=f.toGeoJSON(x,y,z).geometry
    if(collect){buildings.push([p.name||'',f.id,g]);continue}
    hits.push([p.name||"",p.kind,k,f.id,g])
   }
  }
 }
}
mkdirSync('private/survey',{recursive:true})
await scan(15,false)
if(!hits.length) await scan(14,false)
writeFileSync('private/survey/sites.json',JSON.stringify(hits))
console.log(hits.length,[...new Set(hits.map(h=>h[0]))].filter(x=>/工程技术学院|水利与环境|统计职业|河南大学|财经政法/.test(x)))
if(process.argv.includes('--buildings')){
 await scan(15,true); console.log(buildings.length)
 writeFileSync('private/survey/buildings.json',JSON.stringify(buildings))
}
