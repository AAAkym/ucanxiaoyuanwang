// The T1 generators in tools/blender-pipeline/t1_landmarks use metres in
// campus ENU. Three stores the same points as (east, height, -north).
// Keep complete exterior assemblies on the ground while the rooms separate.
// Test all corners so that a wall crossing a boundary isn't partly anchored.
type Vertex = number[]
type Assembly = (a:Vertex,b:Vertex,c:Vertex,low:number,high:number)=>boolean

function facade(cx:number, cy:number, slope:number) {
  const cos=1/Math.hypot(1,slope), sin=cos*slope
  return {
    local: ([x,,z]:Vertex)=>[(x-cx)*cos-(z+cy)*sin, -(z+cy)*cos-(x-cx)*sin],
    front: (x:number,y:number,h:number)=>[cx+x*cos-y*sin,h,-cy-x*sin-y*cos,-sin,0,cos,0,0,0,0],
  }
}

const readingRoom=facade(.0139,.0616,.01054)
const rotunda=facade(74.4003,262.7845,.01587)

export const anchored: Partial<Record<string,Assembly>> = {
  // Auditorium stops at the west edge of the survey. The separate plaza()
  // contains the entire stair, terrace, rails and 40 m clock, west of it.
  'huel-bldg-central-ne': (a,b,c)=>Math.min(a[0],b[0],c[0])<101.17,
  // The stair, landing, handrails and inscribed entrance project beyond
  // the south reading-room curtain wall. The portal spans three registers.
  'huel-bldg-574058103': (a,b,c,_low,high)=>{
    if (high>13.48) return false
    const span=high<5.18 ? 17.22 : 10.49
    return [a,b,c].every(v=>{
      const [x,y]=readingRoom.local(v)
      return Math.abs(x)<span && y < -33.44
    })
  },
  // Six-column central portico, including its tympanum, in front of the
  // recessed glass wall. The rotunda behind it travels with the roof.
  'henau-bldg-574091420': (a,b,c,low,high)=>{
    if (low<1.49 || high>24.2) return false
    const pts=[a,b,c].map(rotunda.local)
    // Smaller arched fronts of the four end bays stand on the same
    // plinth. Their shafts and cornices must stay with their bases.
    if (pts.every(([x,y])=>y < -17.1 && Math.abs(x)>13.14)) return true
    if (pts.some(([x,y])=>Math.abs(x)>14.03 || y> -11.8)) return false
    return pts.some(([,y])=>y< -14.95) ||
      (low>=15.54 && pts.every(([x,y])=>Math.abs(x)<12.61 && y<=-11.83))
  },
  // Yinglin's ten columns and pediment end at the foyer plane. The
  // fanlight and barrel vault behind it are part of the moving roof.
  'henau-bldg-574392449': (a,b,c,low,high)=>{
    if (low<1.59 || high>20.6) return false
    const front=-Math.max(a[2],b[2],c[2])-547.5291
    const back=-Math.min(a[2],b[2],c[2])-547.5291
    const width=Math.max(Math.abs(a[0]-2.5065),Math.abs(b[0]-2.5065),Math.abs(c[0]-2.5065))
    if (back> -45.64 || width>26.1) return false
    return front< -53.5 || (low>=13.37 && low<15.47 && front>=-45.66)
      || (width<13.1 && low>5 && high<7.4 && front< -46)
  },
}

// Only project horizontal structural faces of the relevant volume. Using
// every upward-facing triangle repeats canopies, roof overhangs, ornaments
// and even sloping skylights as floor plates all the way to street level.
export function structuralDeck(id:string, top:number, cut:number) {
  const at=(h:number)=>Math.abs(top-h)<.002
  switch(id) {
    // Use only the horizontal roof plate, including courtyard voids. The
    // 180 mm slab is shared by the photo-indexed HUEL generators.
    case 'huel-bldg-574058097':
    case 'huel-bldg-574058098':
    case 'huel-bldg-574058100': return at(26.18)
    case 'huel-bldg-east-s': return at(22.18)
    case 'huel-bldg-574058125': return at(13.18)
    case 'huel-bldg-574058136': return at(16.18)
    case 'huel-bldg-central-ne':
      // Main hall, service cores and the three narrow glazed galleries.
      return cut<20.12 && (at(20.31)||at(19.54)||at(19.45)||at(19.13)||at(18.91))
    case 'huel-bldg-central-w':
      return at(19.94)
    case 'huel-bldg-574058103':
      return cut<56.83 ? at(48.52) : at(56.972)
    case 'huel-bldg-574058101':
      // Each roof is recessed 1 m behind its parapet. Stop at the
      // corresponding setback instead of projecting across the courtyard.
      return cut<23.5 && top+1>=cut-.001 &&
        (at(22.5)||at(18.32)||at(23.8)||at(25)||at(21.69)||at(23.22))
    case 'henau-bldg-574091420':
      return top>=cut-.01 && (at(19.2)||at(13.84)||at(17.3)||at(17.58))
    case 'henau-bldg-574392449':
      return at(16.205)||at(16.1)
    case 'henau-bldg-1079770665':
      return at(8.76)
    // Both the north gate and the paired Huel gate towers already
    // have closed ends at the lintels. Never bridge their open spans.
    default: return false
  }
}


// The four arched bay fronts double as the end walls of the library
// wings. Close the exposed returns behind them, stopping at each setback.
export function closeLibraryBays(cuts:number[],vertex:(v:Vertex,floor:number)=>void) {
  for (const side of [-1,1]) {
    for (const [x,width,top] of [[18.32,9.4,17.55],[50.24,9.1,13.54]]) {
      let bottom=1.5
      for (let f=0; bottom<top; ++f) {
        const end=Math.min(cuts[f] ?? top,top)
        const left=side*x-width/2, right=side*x+width/2
        const a=rotunda.front(left,-17.34,bottom), b=rotunda.front(right,-17.34,bottom)
        const c=rotunda.front(right,-17.34,end), d=rotunda.front(left,-17.34,end)
        for (const v of [a,b,c,a,c,d]) vertex(v,f)
        bottom=end
      }
    }
  }
}
