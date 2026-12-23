// Keep the 24 MiB PMREM inflate and stream copies off the map's main thread.
self.onmessage = async ({data:url}:MessageEvent<string>) => {
  try {
    const response=await fetch(url,{mode:'same-origin'})
    if (response.ok && response.body) {
      const stream=response.body.pipeThrough(new DecompressionStream('gzip'))
      const buffer=await new Response(stream).arrayBuffer()
      self.postMessage(buffer,{transfer:[buffer]})
      return
    }
  } catch { /* The renderer can still generate PMREM from the source HDR. */ }
  self.postMessage(null)
}
export {}
