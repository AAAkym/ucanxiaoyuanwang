import * as T from 'three'

export function surfaceFactors(material:T.MeshStandardMaterial):[number,number,number] {
  const brick=/^MAT_WALL_(GRAY_STONE|REDBRICK)$/.test(material.name)
  return [material.roughness,material.metalness,brick?1:0]
}

/** One linear AO atlas per loaded campus. GLTFLoader has already decoded each
 * WebP. No second fetch, resampling, canvas readback or change to UV0. */
export class LandmarkAtlas {
  readonly texture: T.CanvasTexture
  private columns: number
  private rows: number
  private tiles = new Map<string,number>()

  constructor(sources: Map<string,T.Texture>) {
    const side=1024
    this.columns=Math.ceil(Math.sqrt(sources.size))
    this.rows=Math.ceil(sources.size/this.columns)
    const canvas=document.createElement('canvas')
    canvas.width=side*this.columns
    canvas.height=side*this.rows
    const context=canvas.getContext('2d',{alpha:false})!
    for (const [id,ao] of sources) {
      const image=ao.image as ImageBitmap
      if (ao.channel!==1 || image.width!==side || image.height!==side)
        throw new Error('Unexpected landmark AO dimensions or UV set '+id)
      const tile=this.tiles.size
      context.drawImage(image,side*(tile%this.columns),side*Math.floor(tile/this.columns))
      this.tiles.set(id,tile)
    }
    const map=this.texture=new T.CanvasTexture(canvas)
    map.flipY=false
    map.channel=1
    map.name='Campus AO'
  }

  geometry(id:string, original:T.BufferGeometry, material:T.MeshStandardMaterial) {
    // Leave the original UVs intact for the independently clipped storeys.
    const tile=this.tiles.get(id)!
    const x=tile%this.columns, y=Math.floor(tile/this.columns)
    const geometry=new T.BufferGeometry()
    geometry.setIndex(original.index)
    for (const name of ['position','normal','uv']) geometry.setAttribute(name,original.attributes[name])
    const uv=original.attributes.uv1.clone()
    const finish=new T.BufferAttribute(new Float32Array(uv.count*3),3)
    const [rough,metal,brick]=surfaceFactors(material)
    for(let i=0;i<uv.count;i++) {
      uv.setXY(i,(x+uv.getX(i))/this.columns,(y+uv.getY(i))/this.rows)
      finish.setXYZ(i,rough,metal,brick)
    }
    geometry.setAttribute('uv1',uv)
    geometry.setAttribute('finish',finish)
    return geometry
  }
}
