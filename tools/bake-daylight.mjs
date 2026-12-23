// Regenerate the static Three.js CubeUV probe after changing the HDR or Three.js.
// Use the installed renderer with its own PMREMGenerator, without a web server.
import {chromium} from 'playwright-core'
import {existsSync,readFileSync,writeFileSync} from 'node:fs'
import {homedir} from 'node:os'
import {resolve,join} from 'node:path'
import {gzipSync} from 'node:zlib'
import assert from 'node:assert/strict'

const root=resolve(import.meta.dirname,'..')
const three=join(root,'packages/engine/node_modules/three')
const textures=join(root,'public/assets/textures')
const executablePath=[process.env.CHROMIUM_EXEC,chromium.executablePath(),
  join(homedir(),'.cache/ms-playwright/chromium-1259/chrome-linux64/chrome'),'/opt/google/chrome/chrome']
  .find(p=>p&&existsSync(p))
const browser=await chromium.launch({executablePath,args:['--enable-webgl','--ignore-gpu-blocklist','--use-gl=angle','--use-angle=gl-egl']})
try {
  const page=await browser.newPage()
  const origin='http://localhost'
  const modules={
    '/':'<script type="importmap">{"imports":{"three":"/three.module.js"}}</script>',
    '/three.module.js':readFileSync(join(three,'build/three.module.js')),
    '/three.core.js':readFileSync(join(three,'build/three.core.js')),
    '/RGBELoader.js':readFileSync(join(three,'examples/jsm/loaders/RGBELoader.js')),
    '/daylight.hdr':readFileSync(join(textures,'jiangnan_sky_day_2k.hdr')),
  }
  await page.route('**/*',route=>{
    const url=new URL(route.request().url())
    const body=modules[url.pathname]
    if (url.origin!==origin||!body) return route.abort()
    return route.fulfill({body,contentType:url.pathname==='/'?'text/html':url.pathname.endsWith('js')?'application/javascript':'application/octet-stream'})
  })
  await page.goto(origin)
  const info=await page.evaluate(async()=>{
    const T=await import('three'), {RGBELoader}=await import('/RGBELoader.js')
    const renderer=new T.WebGLRenderer()
    const hdr=await new RGBELoader().loadAsync('/daylight.hdr')
    const target=new T.PMREMGenerator(renderer).fromEquirectangular(hdr)
    const {width,height,texture}=target
    if(texture.type!==T.HalfFloatType||texture.mapping!==T.CubeUVReflectionMapping) throw Error('Unexpected PMREM format')
    const data=new Uint16Array(width*height*4)
    renderer.readRenderTargetPixels(target,0,0,width,height,data)
    if(renderer.getContext().getError()!==0) throw Error('PMREM readback failed')
    window.pixels=new Uint8Array(data.buffer)
    return {width,height,size:data.byteLength,revision:T.REVISION}
  })
  const chunks=[]
  for(let i=0;i<info.size;i+=512*1024) {
    const b64=await page.evaluate(i=>{
      let raw=''
      for(let j=i;j<i+512*1024;j+=16384) raw+=String.fromCharCode(...window.pixels.subarray(j,j+16384))
      return btoa(raw)
    },i)
    chunks.push(Buffer.from(b64,'base64'))
  }
  const data=Buffer.concat(chunks)
  assert.equal(data.length,info.size)
  assert(data.readUInt16LE(6)===0x3c00 && data.readUInt16LE(0)>0,'Empty probe')
  const packed=gzipSync(data,{level:9})
  writeFileSync(join(textures,'jiangnan_daylight.cubeuv.gz'),packed)
  console.log(info,'compressed',packed.length)
} finally { await browser.close() }
